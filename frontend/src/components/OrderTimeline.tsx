import React from "react";
import { CheckCircle2, Circle, XCircle } from "lucide-react";
import { OrderStatusEvent } from "../types";

interface OrderTimelineProps {
  status: string;
  history: OrderStatusEvent[];
}

const STAGES = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
];

export const OrderTimeline: React.FC<OrderTimelineProps> = ({ status, history }) => {
  if (status === "CANCELLED") {
    const cancelEvent = history.find((h) => h.status === "CANCELLED");
    return (
      <div className="p-3 rounded-xl bg-[#C64A4A]/10 border border-[#C64A4A]/30 flex items-center justify-between gap-2 text-xs text-[#C64A4A]">
        <span className="inline-flex items-center gap-1.5 font-semibold">
          <XCircle className="w-4 h-4" />
          Order Cancelled
        </span>
        {cancelEvent && (
          <span className="text-[11px]">
            {new Date(cancelEvent.created_at).toLocaleTimeString([], {
              hour: "2-digit",
              minute: "2-digit",
            })}
          </span>
        )}
      </div>
    );
  }

  const currentIdx = STAGES.indexOf(status);

  return (
    <div className="grid grid-cols-5 gap-1.5">
      {STAGES.map((st, idx) => {
        const done = idx <= currentIdx;
        const event = history.find((h) => h.status === st);
        return (
          <div key={st} className="space-y-1">
            <div
              className={`h-1.5 rounded-full transition-colors ${
                done ? "bg-[#27845B]" : "bg-[#EBC7BE]"
              }`}
            />
            <div className="flex items-center justify-center gap-1">
              {done ? (
                <CheckCircle2 className="w-3 h-3 text-[#27845B] shrink-0 hidden sm:inline" />
              ) : (
                <Circle className="w-3 h-3 text-[#EBC7BE] shrink-0 hidden sm:inline" />
              )}
              <span
                className={`text-[9px] sm:text-[10px] font-medium truncate ${
                  done ? "text-[#252323]" : "text-[#9A8E8E]"
                }`}
              >
                {st.replace(/_/g, " ")}
              </span>
            </div>
            {event && (
              <div className="text-[9px] text-center text-[#6A5F5F]">
                {new Date(event.created_at).toLocaleTimeString([], {
                  hour: "2-digit",
                  minute: "2-digit",
                })}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
};
