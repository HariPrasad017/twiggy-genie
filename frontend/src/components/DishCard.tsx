import React from "react";
import { AlertTriangle, Clock, Flame, Plus, ShieldCheck } from "lucide-react";
import { Dish } from "../types";

interface DishCardProps {
  dish: Dish;
  adding: boolean;
  onAdd: (dish: Dish) => void;
}

export const DishCard: React.FC<DishCardProps> = ({ dish, adding, onAdd }) => {
  const vegDotColor =
    dish.veg_type === "veg"
      ? "bg-[#27845B]"
      : dish.veg_type === "egg"
      ? "bg-[#C88925]"
      : "bg-[#C64A4A]";

  const allergenText =
    dish.allergen_info_complete === false
      ? "Allergen info incomplete (not verified allergen-free)"
      : dish.allergens.length > 0
      ? `Contains: ${dish.allergens.join(", ")}`
      : "No listed allergens";

  return (
    <div
      className={`p-4 rounded-2xl border flex flex-col justify-between gap-3 transition shadow-warm-sm ${
        dish.safety_ok
          ? "bg-white border-[#EBC7BE]"
          : "bg-[#C64A4A]/5 border-[#C64A4A]/35"
      }`}
    >
      <div className="space-y-2">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <span
              className={`w-2.5 h-2.5 rounded-full shrink-0 ${vegDotColor}`}
              title={dish.veg_type}
            />
            <h5 className="font-display font-bold text-sm text-[#252323] truncate">
              {dish.name}
            </h5>
          </div>
          <span className="font-bold text-sm text-[#EF654A] shrink-0">
            ₹{dish.price}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 text-xs text-[#6A5F5F]">
          <span
            className={`px-2 py-0.5 rounded-full text-[10px] font-bold tracking-wide uppercase border ${
              dish.veg_type === "veg"
                ? "bg-[#27845B]/10 text-[#27845B] border-[#27845B]/30"
                : dish.veg_type === "egg"
                ? "bg-[#C88925]/10 text-[#8F600D] border-[#C88925]/35"
                : "bg-[#C64A4A]/10 text-[#C64A4A] border-[#C64A4A]/30"
            }`}
          >
            {dish.veg_type === "nonveg" ? "NON-VEG" : dish.veg_type.toUpperCase()}
          </span>
          <span className="inline-flex items-center gap-1">
            <Flame className="w-3.5 h-3.5 text-[#C88925]" />
            Spice {dish.spice_level}/5
          </span>
          <span className="inline-flex items-center gap-1">
            <Clock className="w-3.5 h-3.5" />
            {dish.prep_minutes}m prep
          </span>
          {dish.jain_friendly && (
            <span className="px-2 py-0.5 rounded-full bg-[#27845B]/12 text-[#27845B] border border-[#27845B]/25 text-[11px] font-semibold">
              Jain
            </span>
          )}
        </div>

        <div className="text-[11px] text-[#6A5F5F]">{allergenText}</div>

        {!dish.safety_ok && dish.safety_reason ? (
          <div className="flex items-start gap-1.5 text-[11px] text-[#C64A4A] bg-[#C64A4A]/10 p-2 rounded-xl border border-[#C64A4A]/25">
            <AlertTriangle className="w-3.5 h-3.5 shrink-0 mt-0.5" />
            <span>{dish.safety_reason}</span>
          </div>
        ) : (
          <div className="flex items-center gap-1 text-[11px] font-medium text-[#27845B]">
            <ShieldCheck className="w-3.5 h-3.5" />
            <span>Matches your dietary &amp; allergen settings</span>
          </div>
        )}
      </div>

      <button
        type="button"
        disabled={!dish.safety_ok || adding}
        onClick={() => onAdd(dish)}
        className="w-full py-2 rounded-xl bg-[#EF654A] hover:bg-[#e1563b] text-white text-xs font-semibold flex items-center justify-center gap-1.5 transition disabled:bg-[#F7EFE5] disabled:text-[#9A8E8E] disabled:cursor-not-allowed"
      >
        <Plus className="w-3.5 h-3.5" />
        {adding ? "Adding..." : dish.safety_ok ? "Add to Cart" : "Blocked by Safety Profile"}
      </button>
    </div>
  );
};
