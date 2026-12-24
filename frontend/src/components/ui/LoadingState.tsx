import React from "react";
import { Loader2 } from "lucide-react";

interface LoadingStateProps {
  label?: string;
}

export const LoadingState: React.FC<LoadingStateProps> = ({
  label = "Loading your food companion...",
}) => {
  return (
    <div className="flex items-center justify-center gap-2.5 py-10 text-sm text-[#6A5F5F]">
      <Loader2 className="w-4 h-4 animate-spin text-[#EF654A]" />
      <span>{label}</span>
    </div>
  );
};
