import React, { useMemo, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  AlertTriangle,
  Bot,
  Check,
  Clock,
  Flame,
  Plus,
  ShieldCheck,
  Square,
  User as UserIcon,
  Volume2,
} from "lucide-react";
import {
  ChatMessage as ChatMessageType,
  RecommendedDish,
  Restaurant,
  ToolCallTrace,
} from "../types";
import { RestaurantCard } from "./RestaurantCard";
import { ToolExecutionCard } from "./ToolExecutionCard";

function normalizeMarkdown(raw: string): string {
  if (!raw) return "";
  return raw
    .replace(/<svg[\s\S]*?<\/svg>/gi, "")
    .replace(/^\s*(?:svg)+\s*$/gim, "")
    .replace(/\\([*_`~|])/g, "$1")
    .replace(/\r\n/g, "\n")
    .trim();
}

interface ChatMessageProps {
  message: ChatMessageType;
  isStreaming?: boolean;
  onAddRecommendedDish?: (dish: RecommendedDish) => Promise<void>;
  onViewMenu?: (restaurant: Restaurant) => void;
}

function dedupeToolCalls(toolCalls?: ToolCallTrace[]): ToolCallTrace[] {
  if (!toolCalls || toolCalls.length === 0) return [];
  const seen = new Set<string>();
  const out: ToolCallTrace[] = [];
  for (const tc of toolCalls) {
    const key = `${tc.tool}:${JSON.stringify(tc.arguments || {})}`;
    if (!seen.has(key)) {
      seen.add(key);
      out.push(tc);
    }
  }
  return out;
}

function deriveSafetyChecks(toolCalls?: ToolCallTrace[]): string[] {
  if (!toolCalls || toolCalls.length === 0) return [];
  const checks = new Set<string>();
  for (const tc of toolCalls) {
    if (tc.is_error) continue;
    if (tc.tool === "search_restaurants") {
      checks.add("Availability checked");
    }
    if (tc.tool === "get_menu") {
      checks.add("Menu safety verified");
    }
    if (tc.tool === "add_to_cart") {
      checks.add("Diet & allergen rules verified");
    }
    if (tc.tool === "preview_order") {
      checks.add("Budget & preview checked");
    }
  }
  return Array.from(checks);
}

export const ChatMessage: React.FC<ChatMessageProps> = ({
  message,
  isStreaming,
  onAddRecommendedDish,
  onViewMenu,
}) => {
  const isUser = message.role === "user";
  const uniqueTools = useMemo(() => dedupeToolCalls(message.tool_calls), [message.tool_calls]);
  const safetyChecks = !isUser ? deriveSafetyChecks(uniqueTools) : [];
  const [addingId, setAddingId] = useState<string | null>(null);
  const [addedIds, setAddedIds] = useState<Record<string, boolean>>({});
  const [addError, setAddError] = useState<string | null>(null);
  const [speaking, setSpeaking] = useState(false);

  const canSpeak =
    typeof window !== "undefined" &&
    "speechSynthesis" in window &&
    typeof SpeechSynthesisUtterance !== "undefined";

  const handleToggleSpeak = () => {
    if (!canSpeak) return;
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    const plain = message.content
      .replace(/```[\s\S]*?```/g, " ")
      .replace(/[*_`#>|~]/g, "")
      .replace(/\s+/g, " ")
      .trim();
    if (!plain) return;
    window.speechSynthesis.cancel();
    const utt = new SpeechSynthesisUtterance(plain.slice(0, 800));
    utt.lang = "en-IN";
    utt.onend = () => setSpeaking(false);
    utt.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utt);
  };

  const handleAdd = async (dish: RecommendedDish) => {
    if (!onAddRecommendedDish || addingId) return;
    setAddingId(dish.id);
    setAddError(null);
    try {
      await onAddRecommendedDish(dish);
      setAddedIds((prev) => ({ ...prev, [dish.id]: true }));
      setTimeout(() => {
        setAddedIds((prev) => ({ ...prev, [dish.id]: false }));
      }, 2200);
    } catch (err) {
      setAddError(err instanceof Error ? err.message : `Could not add ${dish.name} to cart.`);
    } finally {
      setAddingId(null);
    }
  };

  const renderedMarkdown = useMemo(
    () => (isUser ? "" : normalizeMarkdown(message.content)),
    [isUser, message.content]
  );

  const filterChips = useMemo(() => {
    const af = message.applied_filters;
    if (!af) return [];
    const chips: string[] = [];
    if (af.diet) {
      chips.push(`${af.diet}${af.diet_source === "saved_profile" ? " (profile)" : ""}`);
    }
    if (af.max_price != null) {
      chips.push(`≤ ₹${Math.round(af.max_price)}${af.budget_source === "saved_profile" ? " (profile)" : ""}`);
    }
    if (af.cuisine) chips.push(af.cuisine);
    if (af.spice_preference) chips.push(af.spice_preference);
    if (af.allergens_excluded && af.allergens_excluded.length > 0) {
      chips.push(`No ${af.allergens_excluded.join(", ")}`);
    }
    return chips;
  }, [message.applied_filters]);

  const showRestaurantCards =
    !isUser &&
    message.recommended_restaurants &&
    message.recommended_restaurants.length > 0 &&
    message.presentation === "restaurant_recommendations";

  const showDishCards =
    !isUser &&
    message.presentation !== "category_summary" &&
    message.recommended_dishes &&
    message.recommended_dishes.length > 0;

  return (
    <div className={`flex gap-3 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && (
        <div className="w-8 h-8 rounded-2xl bg-[#EF654A] text-white flex items-center justify-center shrink-0 mt-0.5 shadow-warm-sm">
          <Bot className="w-4 h-4" />
        </div>
      )}

      <div className={`max-w-[92%] sm:max-w-[84%] space-y-2.5 min-w-0 ${isUser ? "items-end" : ""}`}>
        {!isUser && uniqueTools.length > 0 && (
          <div className="space-y-1.5">
            {uniqueTools.map((tc, idx) => (
              <ToolExecutionCard key={`${tc.tool}-${idx}`} trace={tc} />
            ))}
          </div>
        )}

        <div
          className={`px-4 py-3 rounded-2xl text-sm leading-relaxed shadow-warm-sm min-w-0 overflow-hidden ${
            isUser
              ? "bg-[#482C42] text-white rounded-br-sm whitespace-pre-wrap"
              : "bg-white border border-[#EBC7BE] text-[#252323] rounded-bl-sm"
          }`}
        >
          {isUser ? (
            message.content
          ) : renderedMarkdown ? (
            <div className="space-y-2 [&>p:last-child]:mb-0 break-words">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  h1: ({ children }) => (
                    <h1 className="font-display text-base font-bold text-[#252323] mt-2 mb-1">
                      {children}
                    </h1>
                  ),
                  h2: ({ children }) => (
                    <h2 className="font-display text-sm font-bold text-[#252323] mt-2 mb-1">
                      {children}
                    </h2>
                  ),
                  h3: ({ children }) => (
                    <h3 className="font-display text-xs font-bold uppercase tracking-wide text-[#482C42] mt-2 mb-1">
                      {children}
                    </h3>
                  ),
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
                  blockquote: ({ children }) => (
                    <blockquote className="border-l-2 border-[#EF654A] pl-3 py-0.5 text-[#6A5F5F] italic my-1.5">
                      {children}
                    </blockquote>
                  ),
                  hr: () => <hr className="border-[#EBC7BE] my-2" />,
                  a: ({ href, children }) => (
                    <a
                      href={href}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-[#EF654A] underline hover:opacity-80"
                    >
                      {children}
                    </a>
                  ),
                  table: ({ children }) => (
                    <div className="my-2 overflow-x-auto rounded-xl border border-[#EBC7BE]">
                      <table className="min-w-full text-xs text-left border-collapse">
                        {children}
                      </table>
                    </div>
                  ),
                  thead: ({ children }) => (
                    <thead className="bg-[#F7EFE5] text-[#482C42] font-semibold">
                      {children}
                    </thead>
                  ),
                  tbody: ({ children }) => (
                    <tbody className="divide-y divide-[#EBC7BE]/70">{children}</tbody>
                  ),
                  tr: ({ children }) => (
                    <tr className="hover:bg-[#FFF9F1] transition-colors">{children}</tr>
                  ),
                  th: ({ children }) => (
                    <th className="px-3 py-2 font-semibold whitespace-nowrap">{children}</th>
                  ),
                  td: ({ children }) => (
                    <td className="px-3 py-2 align-top">{children}</td>
                  ),
                  pre: ({ children }) => (
                    <pre className="my-2 p-3 rounded-xl bg-[#F7EFE5] border border-[#EBC7BE] overflow-x-auto text-xs font-mono text-[#252323]">
                      {children}
                    </pre>
                  ),
                  code: ({ className, children }) => {
                    const isBlock = Boolean(className && className.includes("language-"));
                    return isBlock ? (
                      <code className="font-mono text-xs">{children}</code>
                    ) : (
                      <code className="px-1.5 py-0.5 rounded bg-[#F7EFE5] text-[#482C42] font-mono text-xs">
                        {children}
                      </code>
                    );
                  },
                }}
              >
                {renderedMarkdown}
              </ReactMarkdown>
            </div>
          ) : isStreaming ? (
            "Checking safe restaurants and menus for you..."
          ) : (
            ""
          )}
          {isStreaming && renderedMarkdown && (
            <span className="inline-block w-1.5 h-4 ml-1 bg-[#EF654A] align-middle animate-pulse" />
          )}
        </div>

        {/* Applied filter chips */}
        {!isUser && filterChips.length > 0 && (showDishCards || showRestaurantCards) && (
          <div className="flex flex-wrap gap-1.5">
            {filterChips.map((chip) => (
              <span
                key={chip}
                className="px-2 py-0.5 rounded-full bg-[#F7EFE5] border border-[#EBC7BE] text-[10px] font-medium text-[#482C42]"
              >
                {chip}
              </span>
            ))}
          </div>
        )}

        {/* Interactive Restaurant Recommendation Cards */}
        {showRestaurantCards && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-0.5">
            {message.recommended_restaurants!.map((r) => (
              <RestaurantCard
                key={r.id}
                restaurant={r}
                onSelect={(rest) => onViewMenu?.(rest)}
              />
            ))}
          </div>
        )}

        {/* Interactive Recommended Dish Cards with explicit Add to Cart */}
        {showDishCards && (
          <div className="space-y-2 pt-0.5">
            {addError && (
              <div
                role="alert"
                className="flex items-start gap-1.5 text-xs text-[#C64A4A] bg-[#C64A4A]/10 p-2.5 rounded-xl border border-[#C64A4A]/25"
              >
                <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
                <span>{addError}</span>
              </div>
            )}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {message.recommended_dishes!.map((d) => {
                const vegDot =
                  d.veg_type === "veg"
                    ? "bg-[#27845B]"
                    : d.veg_type === "egg"
                    ? "bg-[#C88925]"
                    : "bg-[#C64A4A]";
                const isAdded = Boolean(addedIds[d.id]);
                const allergenIncomplete = d.allergen_info_complete === false;
                const allergenLabel = allergenIncomplete
                  ? "Allergen info incomplete (not verified allergen-free)"
                  : d.allergens && d.allergens.length > 0
                  ? `Contains: ${d.allergens.join(", ")}`
                  : "Verified none listed";

                return (
                  <div
                    key={d.id}
                    className="p-3.5 rounded-2xl bg-white border border-[#EBC7BE] shadow-warm-sm flex flex-col justify-between gap-2.5"
                  >
                    <div className="space-y-1.5">
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex items-center gap-1.5 min-w-0">
                          <span
                            className={`w-2.5 h-2.5 rounded-full shrink-0 ${vegDot}`}
                            title={d.veg_type}
                          />
                          <div className="font-display font-bold text-xs text-[#252323] truncate">
                            {d.name}
                          </div>
                        </div>
                        <span className="font-bold text-xs text-[#EF654A] shrink-0">
                          ₹{d.price}
                        </span>
                      </div>
                      <p className="text-[11px] text-[#6A5F5F] truncate">
                        {d.restaurant_name} • <span className="font-mono text-[10px]">{d.id}</span>
                      </p>
                      <div className="flex flex-wrap items-center gap-2 text-[11px] text-[#6A5F5F]">
                        <span
                          className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold uppercase border ${
                            d.veg_type === "veg"
                              ? "bg-[#27845B]/10 text-[#27845B] border-[#27845B]/30"
                              : d.veg_type === "egg"
                              ? "bg-[#C88925]/10 text-[#8F600D] border-[#C88925]/35"
                              : "bg-[#C64A4A]/10 text-[#C64A4A] border-[#C64A4A]/30"
                          }`}
                        >
                          {d.veg_type === "nonveg" ? "NON-VEG" : d.veg_type.toUpperCase()}
                        </span>
                        <span className="inline-flex items-center gap-0.5">
                          <Flame className="w-3 h-3 text-[#C88925]" /> {d.spice_level}/5
                        </span>
                        {d.estimated_eta_minutes != null && (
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
                      <div
                        className={`text-[10px] flex items-center gap-1 ${
                          allergenIncomplete ? "text-[#C88925]" : "text-[#27845B]"
                        }`}
                      >
                        {allergenIncomplete ? (
                          <AlertTriangle className="w-3 h-3 shrink-0" />
                        ) : (
                          <ShieldCheck className="w-3 h-3 shrink-0" />
                        )}
                        <span className="truncate">{allergenLabel}</span>
                      </div>
                    </div>

                    {onAddRecommendedDish && (
                      <button
                        type="button"
                        disabled={addingId === d.id}
                        onClick={() => handleAdd(d)}
                        className={`w-full py-1.5 rounded-xl text-white text-xs font-semibold flex items-center justify-center gap-1 transition disabled:opacity-50 ${
                          isAdded
                            ? "bg-[#27845B] hover:bg-[#226f4d]"
                            : "bg-[#EF654A] hover:bg-[#e1563b]"
                        }`}
                      >
                        {isAdded ? (
                          <>
                            <Check className="w-3.5 h-3.5" /> Added to Cart
                          </>
                        ) : (
                          <>
                            <Plus className="w-3.5 h-3.5" />
                            {addingId === d.id ? "Adding..." : "Add to Cart"}
                          </>
                        )}
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {!isUser && (safetyChecks.length > 0 || (canSpeak && !isStreaming && renderedMarkdown)) && (
          <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
            {safetyChecks.map((label) => (
              <span
                key={label}
                className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-[#27845B]/10 border border-[#27845B]/25 text-[11px] font-medium text-[#27845B]"
              >
                <ShieldCheck className="w-3 h-3" />
                {label}
              </span>
            ))}
            {canSpeak && !isStreaming && renderedMarkdown && (
              <button
                type="button"
                onClick={handleToggleSpeak}
                aria-label={speaking ? "Stop reading response" : "Read response aloud"}
                className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-[#F7EFE5] border border-[#EBC7BE] text-[11px] font-medium text-[#482C42] hover:border-[#EF654A] transition"
              >
                {speaking ? <Square className="w-3 h-3" /> : <Volume2 className="w-3 h-3" />}
                {speaking ? "Stop" : "Listen"}
              </button>
            )}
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
