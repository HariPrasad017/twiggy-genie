import React from "react";
import { LucideIcon } from "lucide-react";

interface IntelligenceCardProps {
  title: string;
  value: string | number;
  subtitle?: string;
  icon?: LucideIcon;
  accent?: "coral" | "plum" | "success" | "warning" | "default";
  onClick?: () => void;
  actionLabel?: string;
}

const ACCENT_ICON: Record<NonNullable<IntelligenceCardProps["accent"]>, string> = {
  coral: "bg-[#EF654A]/12 text-[#EF654A] border-[#EF654A]/25",
  plum: "bg-[#482C42]/10 text-[#482C42] border-[#482C42]/20",
  success: "bg-[#27845B]/12 text-[#27845B] border-[#27845B]/25",
  warning: "bg-[#F4B544]/20 text-[#9A6714] border-[#F4B544]/40",
  default: "bg-[#F7EFE5] text-[#482C42] border-[#EBC7BE]",
};

export const IntelligenceCard: React.FC<IntelligenceCardProps> = ({
  title,
  value,
  subtitle,
  icon: Icon,
  accent = "default",
  onClick,
  actionLabel,
}) => {
  return (
    <div
      className={`rounded-2xl bg-white border border-[#EBC7BE]/80 p-4 shadow-warm-sm flex flex-col justify-between gap-3 transition ${
        onClick ? "hover:border-[#EF654A] hover:shadow-warm-md cursor-pointer" : ""
      }`}
      onClick={onClick}
      role={onClick ? "button" : undefined}
      tabIndex={onClick ? 0 : undefined}
      onKeyDown={
        onClick
          ? (e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                onClick();
              }
            }
          : undefined
      }
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-ui text-xs font-semibold uppercase tracking-wider text-[#6A5F5F]">
          {title}
        </span>
        {Icon && (
          <div
            className={`w-9 h-9 rounded-xl border flex items-center justify-center ${ACCENT_ICON[accent]}`}
          >
            <Icon className="w-4 h-4" />
          </div>
        )}
      </div>

      <div>
        <div className="font-display text-lg font-bold text-[#252323] truncate">
          {value}
        </div>
        {subtitle && (
          <p className="text-xs text-[#6A5F5F] mt-1 truncate">{subtitle}</p>
        )}
      </div>

      {actionLabel && (
        <div className="text-xs font-semibold text-[#EF654A] pt-2 border-t border-[#F7EFE5]">
          {actionLabel} →
        </div>
      )}
    </div>
  );
};
