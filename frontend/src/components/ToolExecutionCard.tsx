import React, { useState } from "react";
import { AlertCircle, CheckCircle2, ChevronDown, ChevronRight, Wrench } from "lucide-react";
import { ToolCallTrace } from "../types";

interface ToolExecutionCardProps {
  trace: ToolCallTrace;
}

const FRIENDLY_NAMES: Record<string, string> = {
  search_restaurants: "Searched open restaurants",
  get_menu: "Checked menu & safety",
  add_to_cart: "Added item to cart",
  view_cart: "Checked your cart",
  preview_order: "Prepared order preview",
  place_order: "Confirmed & placed order",
  track_order: "Checked live order status",
  cancel_order: "Cancelled order",
};

function summarizeResult(trace: ToolCallTrace): string {
  const res = trace.result as Record<string, unknown> | null;
  if (!res || typeof res !== "object") return "Completed";
  if (trace.is_error && typeof res.error === "string") return res.error;

  switch (trace.tool) {
    case "search_restaurants":
      return `Found ${String(res.count ?? 0)} open restaurant(s)`;
    case "get_menu": {
      const dishes = Array.isArray(res.dishes) ? res.dishes.length : 0;
      return `Reviewed ${dishes} dish(es)`;
    }
    case "add_to_cart":
    case "view_cart":
      return `${String(res.item_count ?? 0)} item(s) • ₹${Number(res.total ?? 0).toFixed(2)}`;
    case "preview_order":
      return `Total ₹${Number(res.total ?? 0).toFixed(2)} • ETA ${String(res.eta_minutes ?? "-")}m`;
    case "place_order":
      return `Status: ${String(res.status ?? "PLACED")}`;
    case "track_order":
      return `Status: ${String(res.status ?? "UNKNOWN")}`;
    case "cancel_order":
      return `Status: ${String(res.status ?? "CANCELLED")}`;
    default:
      return "Done";
  }
}

export const ToolExecutionCard: React.FC<ToolExecutionCardProps> = ({ trace }) => {
  const [expanded, setExpanded] = useState(false);

  return (
    <div
      className={`rounded-xl border text-xs transition ${
        trace.is_error
          ? "bg-[#C64A4A]/8 border-[#C64A4A]/30"
          : "bg-[#F7EFE5] border-[#EBC7BE]"
      }`}
    >
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="w-full px-3 py-2 flex items-center justify-between gap-2 text-left"
      >
        <div className="flex items-center gap-2 min-w-0">
          {expanded ? (
            <ChevronDown className="w-3.5 h-3.5 text-[#6A5F5F] shrink-0" />
          ) : (
            <ChevronRight className="w-3.5 h-3.5 text-[#6A5F5F] shrink-0" />
          )}
          <Wrench className="w-3.5 h-3.5 text-[#482C42] shrink-0" />
          <span className="font-medium text-[#252323] truncate">
            {FRIENDLY_NAMES[trace.tool] || trace.tool}
          </span>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <span className="hidden sm:inline text-[11px] text-[#6A5F5F] truncate max-w-[200px]">
            {summarizeResult(trace)}
          </span>
          {trace.is_error ? (
            <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-[#C64A4A]/15 text-[#C64A4A] font-medium">
              <AlertCircle className="w-3 h-3" /> Blocked
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded-full bg-[#27845B]/15 text-[#27845B] font-medium">
              <CheckCircle2 className="w-3 h-3" /> Verified
            </span>
          )}
        </div>
      </button>

      {expanded && (
        <div className="px-3 pb-2.5 pt-1.5 border-t border-[#EBC7BE] space-y-1 font-mono text-[11px] bg-white/70 rounded-b-xl">
          <div className="text-[#482C42]">
            <span className="font-semibold">MCP tool:</span> {trace.tool}
          </div>
          <div className="text-[#6A5F5F] break-all">
            <span className="font-semibold text-[#252323]">input:</span>{" "}
            {JSON.stringify(trace.arguments)}
          </div>
          <div className="text-[#252323] break-all">
            <span className="font-semibold text-[#27845B]">result:</span> {summarizeResult(trace)}
          </div>
        </div>
      )}
    </div>
  );
};
