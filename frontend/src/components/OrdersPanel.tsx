import React, { useState } from "react";
import { PackageCheck, RefreshCw, XCircle } from "lucide-react";
import { cancelOrder } from "../api/client";
import { Order } from "../types";
import { OrderTimeline } from "./OrderTimeline";
import { EmptyState } from "./ui/EmptyState";
import { StatusIndicator, StatusTone } from "./ui/StatusIndicator";

interface OrdersPanelProps {
  token: string;
  orders: Order[];
  onRefresh: () => void;
}

function statusTone(status: string): StatusTone {
  if (status === "DELIVERED") return "success";
  if (status === "CANCELLED") return "danger";
  return "coral";
}

export const OrdersPanel: React.FC<OrdersPanelProps> = ({ token, orders, onRefresh }) => {
  const [cancellingId, setCancellingId] = useState<string | null>(null);
  const [error, setError] = useState("");

  const handleCancel = async (orderId: string) => {
    setCancellingId(orderId);
    setError("");
    try {
      await cancelOrder(token, orderId, "Cancelled by user");
      onRefresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel order");
    } finally {
      setCancellingId(null);
    }
  };

  return (
    <div className="rounded-3xl bg-white border border-[#EBC7BE] p-4 sm:p-6 shadow-warm-sm space-y-4">
      <div className="flex items-center justify-between border-b border-[#F7EFE5] pb-3">
        <div className="flex items-center gap-2">
          <PackageCheck className="w-5 h-5 text-[#EF654A]" />
          <h3 className="font-display font-bold text-base text-[#252323]">
            Order History &amp; Live Tracking
          </h3>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          className="text-xs font-semibold text-[#482C42] hover:text-[#EF654A] flex items-center gap-1.5 transition"
        >
          <RefreshCw className="w-3.5 h-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <div
          role="alert"
          className="p-2.5 rounded-xl bg-[#C64A4A]/10 border border-[#C64A4A]/30 text-[#C64A4A] text-xs font-medium"
        >
          {error}
        </div>
      )}

      {orders.length === 0 ? (
        <EmptyState
          icon={PackageCheck}
          title="No orders yet"
          description="Confirmed orders will appear here with real-time delivery status updates."
        />
      ) : (
        <div className="space-y-3.5">
          {orders.map((o) => {
            const canCancel = o.status === "PLACED" || o.status === "ACCEPTED";
            return (
              <div
                key={o.order_id}
                className="p-4 rounded-2xl bg-[#FFF9F1] border border-[#EBC7BE] space-y-3"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h4 className="font-display font-bold text-sm text-[#252323]">
                      {o.restaurant_name || o.restaurant_id}
                    </h4>
                    <p className="text-xs text-[#6A5F5F]">
                      Order #{o.order_id.slice(0, 8)} • {o.delivery_address}
                    </p>
                  </div>
                  <StatusIndicator tone={statusTone(o.status)} label={o.status.replace(/_/g, " ")} />
                </div>

                <div className="text-xs text-[#252323] font-medium">
                  {o.items.map((i) => `${i.quantity}× ${i.dish_name}`).join(", ")}
                </div>

                <OrderTimeline status={o.status} history={o.status_history} />

                <div className="flex items-center justify-between pt-2 border-t border-[#EBC7BE]/60 text-xs">
                  <span className="font-bold text-[#252323]">
                    ₹{o.total.toFixed(2)} • ETA {o.eta_minutes} mins
                  </span>
                  {canCancel && (
                    <button
                      type="button"
                      disabled={cancellingId === o.order_id}
                      onClick={() => handleCancel(o.order_id)}
                      className="inline-flex items-center gap-1 text-[#C64A4A] hover:underline font-semibold disabled:opacity-50"
                    >
                      <XCircle className="w-3.5 h-3.5" />
                      {cancellingId === o.order_id ? "Cancelling..." : "Cancel Order"}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
