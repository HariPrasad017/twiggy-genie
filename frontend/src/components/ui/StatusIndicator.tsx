import React from "react";

export type StatusTone = "coral" | "plum" | "saffron" | "success" | "warning" | "danger" | "neutral";

interface StatusIndicatorProps {
  tone?: StatusTone;
  label: string;
  dot?: boolean;
  mono?: boolean;
  className?: string;
}

const TONE_STYLES: Record<StatusTone, string> = {
  coral: "bg-[#EF654A]/12 text-[#EF654A] border-[#EF654A]/30",
  plum: "bg-[#482C42]/10 text-[#482C42] border-[#482C42]/25",
  saffron: "bg-[#F4B544]/20 text-[#8F600D] border-[#F4B544]/50",
  success: "bg-[#27845B]/12 text-[#27845B] border-[#27845B]/30",
  warning: "bg-[#C88925]/15 text-[#9A6714] border-[#C88925]/35",
  danger: "bg-[#C64A4A]/12 text-[#C64A4A] border-[#C64A4A]/30",
  neutral: "bg-[#F7EFE5] text-[#5E5454] border-[#EBC7BE]",
};

const DOT_STYLES: Record<StatusTone, string> = {
  coral: "bg-[#EF654A]",
  plum: "bg-[#482C42]",
  saffron: "bg-[#F4B544]",
  success: "bg-[#27845B]",
  warning: "bg-[#C88925]",
  danger: "bg-[#C64A4A]",
  neutral: "bg-[#5E5454]",
};

export const StatusIndicator: React.FC<StatusIndicatorProps> = ({
  tone = "neutral",
  label,
  dot = true,
  mono = false,
  className = "",
}) => {
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border ${
        TONE_STYLES[tone]
      } ${mono ? "font-mono text-[11px]" : "font-ui"} ${className}`}
    >
      {dot && <span className={`w-1.5 h-1.5 rounded-full ${DOT_STYLES[tone]}`} />}
      {label}
    </span>
  );
};
