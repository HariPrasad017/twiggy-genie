import React from "react";
import { AlertTriangle, CheckCircle2, Clock, Lock, ShieldCheck } from "lucide-react";
import { OrderPreview as OrderPreviewType } from "../types";

interface OrderPreviewProps {
  preview: OrderPreviewType;
  ackOver2000: boolean;
  onToggleAckOver2000: (val: boolean) => void;
  onCancelPreview: () => void;
  onConfirmPlace: () => void;
  loading: boolean;
}

export const OrderPreview: React.FC<OrderPreviewProps> = ({
  preview,
  ackOver2000,
  onToggleAckOver2000,
  onCancelPreview,
  onConfirmPlace,
  loading,
}) => {
  const expiresTime = new Date(preview.expires_at).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });

  return (
    <div className="rounded-2xl bg-[#FFF9F1] border-2 border-[#EF654A]/40 p-4 space-y-3 animate-gentle-in">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-bold text-[#482C42]">
          <Lock className="w-4 h-4 text-[#EF654A]" />
          <span>Confirm Your Order</span>
        </div>
        <span className="text-[11px] font-medium text-[#6A5F5F]">
          Valid until {expiresTime}
        </span>
      </div>

      <div className="p-3 rounded-xl bg-white border border-[#EBC7BE] space-y-1.5">
        <div className="text-xs text-[#252323]">
          Deliver to: <span className="font-semibold">{preview.delivery_address}</span>
        </div>
        <div className="flex flex-wrap items-center gap-3 text-xs text-[#27845B] font-medium">
          <span className="inline-flex items-center gap-1">
            <Clock className="w-3.5 h-3.5" /> ETA ~{preview.eta_minutes} mins
          </span>
          <span className="inline-flex items-center gap-1">
            <ShieldCheck className="w-3.5 h-3.5" /> Diet &amp; allergens verified
          </span>
        </div>
        <div className="font-mono text-[10px] text-[#6A5F5F] break-all pt-1">
          Confirmation ID: {preview.confirmation_id}
        </div>
      </div>

      {preview.warnings.length > 0 && (
        <div className="p-2.5 rounded-xl bg-[#F4B544]/15 border border-[#F4B544]/50 text-xs text-[#8F600D] flex items-start gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>{preview.warnings.join(" ")}</span>
        </div>
      )}

      {preview.requires_over_2000_ack && (
        <label className="flex items-start gap-2.5 p-3 rounded-xl bg-[#C64A4A]/10 border border-[#C64A4A]/30 text-xs text-[#252323] cursor-pointer">
          <input
            type="checkbox"
            checked={ackOver2000}
            onChange={(e) => onToggleAckOver2000(e.target.checked)}
            className="mt-0.5 accent-[#EF654A]"
          />
          <span>
            I explicitly confirm placing this order above ₹2,000 (
            <strong className="text-[#C64A4A]">₹{preview.total.toFixed(2)}</strong>).
          </span>
        </label>
      )}

      <div className="flex gap-2 pt-1">
        <button
          type="button"
          onClick={onCancelPreview}
          disabled={loading}
          className="flex-1 py-2.5 rounded-xl bg-white border border-[#EBC7BE] text-xs font-semibold text-[#482C42] hover:bg-[#F7EFE5]"
        >
          Back
        </button>
        <button
          type="button"
          disabled={loading || (preview.requires_over_2000_ack && !ackOver2000)}
          onClick={onConfirmPlace}
          className="flex-1 py-2.5 rounded-xl bg-[#27845B] hover:bg-[#1f6d4b] text-white text-xs font-semibold flex items-center justify-center gap-1.5 disabled:opacity-40"
        >
          <CheckCircle2 className="w-3.5 h-3.5" />
          {loading ? "Placing Order..." : "Place Order"}
        </button>
      </div>
    </div>
  );
};
