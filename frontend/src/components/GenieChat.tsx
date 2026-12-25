import React, { useEffect, useRef, useState } from "react";
import { Loader2, Mic, MicOff, Send, Sparkles, X } from "lucide-react";
import { updateProfile } from "../api/client";
import { useConversation } from "../context/ConversationContext";
import {
  OrderingModeType,
  RecommendedDish,
  Restaurant,
} from "../types";
import { ChatMessage } from "./ChatMessage";
import { StatusIndicator } from "./ui/StatusIndicator";

interface GenieChatProps {
  token: string;
  orderingMode?: OrderingModeType;
  onOrderingModeChanged?: (mode: OrderingModeType) => void;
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
  orderingMode = "individual",
  onOrderingModeChanged,
  initialPrompt,
  onConsumeInitialPrompt,
}) => {
  const {
    messages,
    streaming,
    restoring,
    providerName,
    sendMessage: sendConversationMessage,
    addRecommendedDish,
  } = useConversation();
  const [updatingMode, setUpdatingMode] = useState(false);
  const [input, setInput] = useState("");
  const [listening, setListening] = useState(false);
  const [voiceError, setVoiceError] = useState<string | null>(null);
  const recognitionRef = useRef<any>(null);
  const endRef = useRef<HTMLDivElement | null>(null);
  const lastInitialPromptRef = useRef<string | null>(null);

  const stopVoice = (clear = false) => {
    if (recognitionRef.current) {
      try {
        recognitionRef.current.stop();
      } catch {
        // ignore stop errors
      }
      recognitionRef.current = null;
    }
    setListening(false);
    if (clear) setInput("");
  };

  const toggleVoiceInput = () => {
    setVoiceError(null);
    if (listening) {
      stopVoice(false);
      return;
    }
    const w = window as any;
    const SpeechRec = w.SpeechRecognition || w.webkitSpeechRecognition;
    if (!SpeechRec) {
      setVoiceError("Voice input is not supported in this browser. Please type your message instead.");
      return;
    }
    try {
      const recognition = new SpeechRec();
      recognition.lang = "en-IN";
      recognition.interimResults = true;
      recognition.continuous = false;

      let receivedText = "";
      recognition.onstart = () => {
        setListening(true);
        setVoiceError(null);
      };
      recognition.onresult = (event: any) => {
        let transcript = "";
        for (let i = 0; i < event.results.length; i++) {
          transcript += event.results[i][0].transcript;
        }
        receivedText = transcript.trim();
        setInput(receivedText);
      };
      recognition.onerror = (event: any) => {
        if (event.error === "not-allowed" || event.error === "service-not-allowed") {
          setVoiceError("Microphone permission was denied. Allow microphone access or type your message.");
        } else if (event.error === "no-speech") {
          setVoiceError("No speech detected. Please try again.");
        } else {
          setVoiceError(`Voice recognition error (${event.error}). Please try again.`);
        }
        setListening(false);
      };
      recognition.onend = () => {
        setListening(false);
        recognitionRef.current = null;
        if (!receivedText && !voiceError) {
          setVoiceError("No speech captured. Please tap the microphone and try again.");
        }
      };
      recognitionRef.current = recognition;
      recognition.start();
    } catch {
      setListening(false);
      setVoiceError("Unable to start voice recognition. Please type your message.");
    }
  };

  useEffect(() => {
    return () => {
      if (recognitionRef.current) {
        try {
          recognitionRef.current.stop();
        } catch {
          // ignore unmount cleanup
        }
      }
    };
  }, []);

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || streaming) return;
    setInput("");
    await sendConversationMessage(trimmed);
  };

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, streaming]);

  useEffect(() => {
    if (
      initialPrompt &&
      initialPrompt !== lastInitialPromptRef.current &&
      !streaming
    ) {
      lastInitialPromptRef.current = initialPrompt;
      sendMessage(initialPrompt);
      onConsumeInitialPrompt?.();
    }
    if (!initialPrompt) {
      lastInitialPromptRef.current = null;
    }
  }, [initialPrompt, streaming]);

  const latestDishMessageId = (() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      const m = messages[i];
      if (
        m.role === "assistant" &&
        m.presentation !== "category_summary" &&
        m.recommended_dishes &&
        m.recommended_dishes.length > 0
      ) {
        return m.id;
      }
    }
    return null;
  })();

  const handleAddRecommended = async (dish: RecommendedDish, messageId?: string) => {
    await addRecommendedDish(dish, messageId);
  };

  const handleViewMenu = (restaurant: Restaurant) => {
    sendMessage(`Menu of ${restaurant.name}`);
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

        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label="Ordering mode"
            className="inline-flex rounded-xl bg-[#F7EFE5] border border-[#EBC7BE] p-0.5 text-xs"
          >
            {(["individual", "mixed"] as OrderingModeType[]).map((modeOpt) => {
              const active = orderingMode === modeOpt;
              return (
                <button
                  key={modeOpt}
                  type="button"
                  disabled={updatingMode || streaming}
                  onClick={async () => {
                    if (active || updatingMode) return;
                    setUpdatingMode(true);
                    try {
                      const updated = await updateProfile(token, { ordering_mode: modeOpt });
                      onOrderingModeChanged?.(updated.ordering_mode);
                    } finally {
                      setUpdatingMode(false);
                    }
                  }}
                  className={`px-2.5 py-1 rounded-lg font-semibold transition ${
                    active
                      ? "bg-[#482C42] text-white shadow-sm"
                      : "text-[#482C42] hover:bg-white/70"
                  }`}
                >
                  {modeOpt === "individual" ? "Individual" : "Mixed / Family"}
                </button>
              );
            })}
          </div>
          {restoring && <StatusIndicator tone="neutral" label="Restoring chat..." />}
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
            onAddRecommendedDish={
              m.id === latestDishMessageId
                ? (dish) => handleAddRecommended(dish, m.id)
                : undefined
            }
            onViewMenu={handleViewMenu}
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

      {/* Voice Status / Error Banner */}
      {(listening || voiceError) && (
        <div className="px-4 py-2 border-t border-[#EBC7BE] bg-[#F7EFE5] flex items-center justify-between gap-2 text-xs">
          {listening ? (
            <span className="text-[#EF654A] font-medium flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-[#EF654A] animate-pulse" />
              Listening... speak clearly, then review and press Send.
            </span>
          ) : (
            <span className="text-[#C64A4A] font-medium">{voiceError}</span>
          )}
          <button
            type="button"
            aria-label={listening ? "Cancel recording" : "Dismiss voice message"}
            onClick={() => {
              if (listening) stopVoice(true);
              setVoiceError(null);
            }}
            className="p-1 rounded-lg hover:bg-white/70 text-[#6A5F5F]"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Input */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (listening) stopVoice(false);
          sendMessage(input);
        }}
        className="p-3.5 border-t border-[#EBC7BE] bg-white flex gap-2"
      >
        <button
          type="button"
          onClick={toggleVoiceInput}
          disabled={streaming}
          aria-label={listening ? "Stop voice recording" : "Start voice input"}
          title={listening ? "Stop listening" : "Speak your order"}
          className={`px-3 py-2.5 rounded-xl border transition flex items-center justify-center shrink-0 disabled:opacity-50 ${
            listening
              ? "bg-[#EF654A] text-white border-[#EF654A]"
              : "bg-[#FFF9F1] text-[#482C42] border-[#EBC7BE] hover:border-[#EF654A]"
          }`}
        >
          {listening ? <MicOff className="w-4 h-4" /> : <Mic className="w-4 h-4" />}
        </button>
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Ask Genie for dosa, spicy veg under ₹300, or checkout..."
          aria-label="Message Genie Assistant"
          className="flex-1 min-w-0 px-4 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323] placeholder:text-[#9A8E8E]"
        />
        <button
          type="submit"
          disabled={streaming || !input.trim()}
          className="px-4 py-2.5 rounded-xl bg-[#EF654A] hover:bg-[#e1563b] text-white text-sm font-semibold flex items-center gap-2 transition disabled:opacity-50 shrink-0"
        >
          {streaming ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
          <span className="hidden sm:inline">Send</span>
        </button>
      </form>
    </div>
  );
};
