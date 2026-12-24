import React from "react";
import { LucideIcon } from "lucide-react";

interface EmptyStateProps {
  icon: LucideIcon;
  title: string;
  description: string;
  action?: React.ReactNode;
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  icon: Icon,
  title,
  description,
  action,
}) => {
  return (
    <div className="rounded-2xl border border-dashed border-[#EBC7BE] bg-[#F7EFE5]/60 p-7 text-center flex flex-col items-center justify-center gap-3">
      <div className="w-11 h-11 rounded-2xl bg-white border border-[#EBC7BE] text-[#482C42] flex items-center justify-center shadow-warm-sm">
        <Icon className="w-5 h-5" />
      </div>
      <div className="space-y-1 max-w-sm">
        <h4 className="font-display text-sm font-bold text-[#252323]">{title}</h4>
        <p className="text-xs text-[#6A5F5F] leading-relaxed">{description}</p>
      </div>
      {action && <div className="pt-1">{action}</div>}
    </div>
  );
};
