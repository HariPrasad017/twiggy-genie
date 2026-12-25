import React, { useState } from "react";
import { AlertTriangle, Minus, Plus, ShieldCheck, ShoppingBag, Trash2, UtensilsCrossed } from "lucide-react";
import { placeOrder, previewOrder, removeCartItem, updateCartItem } from "../api/client";
import { Cart, Order, OrderPreview as OrderPreviewType } from "../types";
import { OrderPreview } from "./OrderPreview";
import { EmptyState } from "./ui/EmptyState";

interface CartPanelProps {
  token: string;
  cart: Cart | null;
  budgetLimit?: number | null;
  onCartChanged: () => void;
  onOrderPlaced: (order: Order) => void;
}

export const CartPanel: React.FC<CartPanelProps> = ({
  token,
  cart,
  budgetLimit,
  onCartChanged,
  onOrderPlaced,
}) => {
  const [preview, setPreview] = useState<OrderPreviewType | null>(null);
  const [ackOver2000, setAckOver2000] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleQty = async (dishId: string, qty: number) => {
    setError("");
    try {
      await updateCartItem(token, dishId, qty);
      setPreview(null);
      onCartChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update quantity");
    }
  };

  const handleRemove = async (dishId: string) => {
    setError("");
    try {
      await removeCartItem(token, dishId);
      setPreview(null);
      onCartChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove item");
    }
  };

  const handlePreview = async () => {
    if (loading) return;
    setLoading(true);
    setError("");
    setAckOver2000(false);
    try {
      const p = await previewOrder(token);
      setPreview(p);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to preview order");
    } finally {
      setLoading(false);
    }
  };

  const handlePlace = async () => {
    if (!preview || loading) return;
    setLoading(true);
    setError("");
    try {
      const order = await placeOrder(token, preview.confirmation_id, ackOver2000);
      setPreview(null);
      onCartChanged();
      onOrderPlaced(order);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to place order");
    } finally {
      setLoading(false);
    }
  };

  const exceedsBudget = Boolean(
    budgetLimit && cart && cart.total > budgetLimit
  );

  return (
    <div className="rounded-3xl bg-white border border-[#EBC7BE] p-4 sm:p-5 shadow-warm-sm space-y-4">
      <div className="flex items-center justify-between border-b border-[#F7EFE5] pb-3">
        <div className="flex items-center gap-2">
          <ShoppingBag className="w-4 h-4 text-[#EF654A]" />
          <h3 className="font-display font-bold text-sm text-[#252323]">
            Your Cart
          </h3>
        </div>
        <span className="text-xs px-2.5 py-0.5 rounded-full bg-[#F7EFE5] border border-[#EBC7BE] text-[#482C42] font-semibold">
          {cart?.item_count || 0} item(s)
        </span>
      </div>

      {error && (
        <div
          role="alert"
          className="p-2.5 rounded-xl bg-[#C64A4A]/10 border border-[#C64A4A]/30 text-[#C64A4A] text-xs font-medium"
        >
          {error}
        </div>
      )}

      {!cart || cart.items.length === 0 ? (
        <EmptyState
          icon={ShoppingBag}
          title="Your cart is empty"
          description="Ask Genie for dish ideas or browse restaurants to add items."
        />
      ) : (
        <>
          <div className="space-y-2.5 max-h-64 overflow-y-auto pr-1">
            {cart.items.map((item) => (
              <div
                key={item.dish_id}
                className="p-3 rounded-2xl bg-[#FFF9F1] border border-[#EBC7BE] flex items-center justify-between gap-2.5"
              >
                <div className="flex items-center gap-2.5 min-w-0">
                  <div className="w-9 h-9 rounded-xl bg-[#F7EFE5] border border-[#EBC7BE] text-[#EF654A] flex items-center justify-center shrink-0">
                    <UtensilsCrossed className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span
                        className={`px-1.5 py-0.5 rounded text-[9px] font-bold uppercase ${
                          item.veg_type === "veg"
                            ? "bg-[#27845B]/12 text-[#27845B]"
                            : item.veg_type === "egg"
                            ? "bg-[#C88925]/15 text-[#8F600D]"
                            : "bg-[#C64A4A]/12 text-[#C64A4A]"
                        }`}
                      >
                        {item.veg_type === "nonveg" ? "NON-VEG" : item.veg_type.toUpperCase()}
                      </span>
                      <p className="text-xs font-bold text-[#252323] truncate">
                        {item.dish_name}
                      </p>
                      {item.member_label && (
                        <span className="px-1.5 py-0.5 rounded-full bg-[#482C42]/10 text-[#482C42] text-[10px] font-semibold">
                          For {item.member_label}
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-[#6A5F5F] truncate">
                      {item.restaurant_name} • ₹{item.unit_price}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    aria-label={`Decrease quantity of ${item.dish_name}`}
                    onClick={() => handleQty(item.dish_id, item.quantity - 1)}
                    className="w-6 h-6 rounded-lg bg-white border border-[#EBC7BE] hover:border-[#EF654A] flex items-center justify-center text-[#252323]"
                  >
                    <Minus className="w-3 h-3" />
                  </button>
                  <span className="text-xs font-bold w-5 text-center text-[#252323]">
                    {item.quantity}
                  </span>
                  <button
                    type="button"
                    aria-label={`Increase quantity of ${item.dish_name}`}
                    onClick={() => handleQty(item.dish_id, item.quantity + 1)}
                    className="w-6 h-6 rounded-lg bg-white border border-[#EBC7BE] hover:border-[#EF654A] flex items-center justify-center text-[#252323]"
                  >
                    <Plus className="w-3 h-3" />
                  </button>
                  <button
                    type="button"
                    aria-label={`Remove ${item.dish_name}`}
                    onClick={() => handleRemove(item.dish_id)}
                    className="p-1 text-[#6A5F5F] hover:text-[#C64A4A] ml-0.5"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <div className="flex items-center gap-1.5 text-[11px] font-medium text-[#27845B] bg-[#27845B]/10 px-3 py-1.5 rounded-xl">
            <ShieldCheck className="w-3.5 h-3.5 shrink-0" />
            <span>
              All items verified • One restaurant per order (mixed veg/non-veg/egg allowed from the same restaurant)
            </span>
          </div>

          {exceedsBudget && budgetLimit && (
            <div className="flex items-start gap-2 text-xs text-[#8F600D] bg-[#F4B544]/20 border border-[#F4B544]/50 px-3 py-2 rounded-xl">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <span>
                Cart total (₹{cart.total.toFixed(2)}) exceeds your saved budget of ₹{budgetLimit.toFixed(0)}.
              </span>
            </div>
          )}

          <div className="border-t border-[#F7EFE5] pt-3 space-y-1.5 text-xs text-[#6A5F5F]">
            <div className="flex justify-between">
              <span>Subtotal</span>
              <span className="font-medium text-[#252323]">₹{cart.subtotal.toFixed(2)}</span>
            </div>
            <div className="flex justify-between">
              <span>Delivery Fee</span>
              <span className="font-medium text-[#252323]">₹{cart.delivery_fee.toFixed(2)}</span>
            </div>
            <div className="flex justify-between">
              <span>Taxes (5%)</span>
              <span className="font-medium text-[#252323]">₹{cart.tax.toFixed(2)}</span>
            </div>
            <div className="flex justify-between text-sm font-bold text-[#252323] pt-2 border-t border-[#F7EFE5]">
              <span>Total</span>
              <span className="text-[#EF654A]">₹{cart.total.toFixed(2)}</span>
            </div>
            {cart.estimated_eta_minutes && (
              <p className="text-[11px] font-medium text-[#27845B]">
                Estimated delivery: ~{cart.estimated_eta_minutes} mins
              </p>
            )}
          </div>

          {!preview ? (
            <button
              type="button"
              disabled={loading}
              onClick={handlePreview}
              className="w-full py-2.5 rounded-xl bg-[#EF654A] hover:bg-[#e1563b] text-white text-sm font-semibold shadow-warm-sm transition disabled:opacity-50"
            >
              {loading ? "Preparing Preview..." : "Preview & Checkout"}
            </button>
          ) : (
            <OrderPreview
              preview={preview}
              ackOver2000={ackOver2000}
              onToggleAckOver2000={setAckOver2000}
              onCancelPreview={() => setPreview(null)}
              onConfirmPlace={handlePlace}
              loading={loading}
            />
          )}
        </>
      )}
    </div>
  );
};
