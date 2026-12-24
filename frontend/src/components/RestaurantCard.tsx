import React from "react";
import { Clock, MapPin, Star, UtensilsCrossed } from "lucide-react";
import { Restaurant } from "../types";
import { StatusIndicator } from "./ui/StatusIndicator";

interface RestaurantCardProps {
  restaurant: Restaurant;
  onSelect: (restaurant: Restaurant) => void;
}

export const RestaurantCard: React.FC<RestaurantCardProps> = ({ restaurant, onSelect }) => {
  return (
    <button
      type="button"
      onClick={() => onSelect(restaurant)}
      className="group text-left rounded-2xl bg-white border border-[#EBC7BE] hover:border-[#EF654A] hover:shadow-warm-md transition overflow-hidden flex flex-col justify-between shadow-warm-sm"
    >
      {/* Tasteful culinary-themed header placeholder (no fabricated photography) */}
      <div className="h-20 w-full bg-[#F7EFE5] border-b border-[#EBC7BE] px-4 py-3 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-10 h-10 rounded-xl bg-white border border-[#EBC7BE] text-[#EF654A] flex items-center justify-center shadow-warm-sm">
            <UtensilsCrossed className="w-4 h-4" />
          </div>
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-[#482C42] block">
              {restaurant.cuisine}
            </span>
            <span className="text-xs font-medium text-[#6A5F5F]">
              {"₹".repeat(restaurant.price_band)} • {restaurant.id}
            </span>
          </div>
        </div>

        <StatusIndicator
          tone={restaurant.is_open ? "success" : "danger"}
          label={restaurant.is_open ? "Open" : "Closed"}
        />
      </div>

      <div className="p-4 space-y-2.5 w-full">
        <div className="flex items-start justify-between gap-2">
          <h4 className="font-display font-bold text-base text-[#252323] group-hover:text-[#EF654A] transition-colors truncate">
            {restaurant.name}
          </h4>
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-lg bg-[#F4B544]/20 border border-[#F4B544]/50 text-xs font-bold text-[#8F600D] shrink-0">
            <Star className="w-3 h-3 fill-[#F4B544] text-[#F4B544]" />
            {restaurant.rating.toFixed(1)}
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-3 text-xs text-[#6A5F5F]">
          <span className="inline-flex items-center gap-1">
            <Clock className="w-3.5 h-3.5 text-[#27845B]" />
            {restaurant.estimated_eta_minutes ?? "--"} mins
          </span>
          <span className="inline-flex items-center gap-1">
            <MapPin className="w-3.5 h-3.5 text-[#EF654A]" />
            {restaurant.distance_km ?? "--"} km
          </span>
          <span>{restaurant.open_hours}</span>
        </div>
      </div>
    </button>
  );
};
