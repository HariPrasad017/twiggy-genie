import React, { useEffect, useState } from "react";
import {
  ArrowRight,
  Compass,
  MapPin,
  PackageCheck,
  Search,
  ShieldAlert,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
} from "lucide-react";
import { addToCart, getRestaurantMenu, searchRestaurants } from "../api/client";
import { Cart, Dish, Order, Restaurant, UserProfile } from "../types";
import { NavSection } from "./SidebarNavigation";
import { IntelligenceCard } from "./ui/IntelligenceCard";
import { StatusIndicator } from "./ui/StatusIndicator";

interface OverviewDashboardProps {
  token: string;
  profile: UserProfile;
  cart: Cart | null;
  orders: Order[];
  onNavigate: (section: NavSection) => void;
  onLaunchGeniePrompt: (prompt: string) => void;
  onSelectCuisine: (cuisine: string) => void;
  onCartUpdated: () => void;
}

export const OverviewDashboard: React.FC<OverviewDashboardProps> = ({
  token,
  profile,
  cart,
  orders,
  onNavigate,
  onLaunchGeniePrompt,
  onSelectCuisine,
  onCartUpdated,
}) => {
  const [quickPrompt, setQuickPrompt] = useState("");
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [featuredDishes, setFeaturedDishes] = useState<Array<Dish & { restaurantName: string }>>([]);
  const [addingId, setAddingId] = useState<string | null>(null);
  const [toast, setToast] = useState<string>("");

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const rests = await searchRestaurants(token, {
          city: profile.city,
          only_open: true,
          limit: 12,
        });
        if (cancelled) return;
        setRestaurants(rests);

        if (rests.length > 0) {
          const menu = await getRestaurantMenu(token, rests[0].id, true);
          if (cancelled) return;
          setFeaturedDishes(
            menu.dishes.slice(0, 4).map((d) => ({
              ...d,
              restaurantName: menu.restaurant.name,
            }))
          );
        } else {
          setFeaturedDishes([]);
        }
      } catch {
        // handled gracefully
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token, profile.city, profile.diet, profile.allergens.join(",")]);

  const cuisines = Array.from(new Set(restaurants.map((r) => r.cuisine))).slice(0, 6);
  const latestOrder = orders[0] || null;
  const activeOrders = orders.filter((o) =>
    ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY"].includes(o.status)
  );

  const handlePromptSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!quickPrompt.trim()) {
      onNavigate("assistant");
      return;
    }
    onLaunchGeniePrompt(quickPrompt.trim());
    setQuickPrompt("");
  };

  const handleQuickAdd = async (dish: Dish) => {
    setAddingId(dish.id);
    setToast("");
    try {
      await addToCart(token, dish.id, 1);
      setToast(`Added ${dish.name} to your cart.`);
      onCartUpdated();
    } catch (err) {
      setToast(err instanceof Error ? err.message : "Could not add dish.");
    } finally {
      setAddingId(null);
    }
  };

  return (
    <div className="space-y-6">
      {/* Greeting & Conversational Search Hero */}
      <section className="rounded-3xl bg-white border border-[#EBC7BE] p-6 sm:p-7 shadow-warm-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-2 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <StatusIndicator tone="coral" label={profile.city} />
              <StatusIndicator tone="success" label={`${profile.diet.toUpperCase()} Profile`} />
            </div>
            <h1 className="font-display text-2xl sm:text-3xl font-extrabold text-[#252323] tracking-tight">
              Hello, {profile.name.split(" ")[0] || "there"} — what sounds good today?
            </h1>
            <p className="text-sm text-[#6A5F5F] flex items-center gap-1.5">
              <MapPin className="w-4 h-4 text-[#EF654A] shrink-0" />
              <span>Delivering to {profile.delivery_address}</span>
            </p>
          </div>

          <button
            type="button"
            onClick={() => onNavigate("assistant")}
            className="px-4 py-2.5 rounded-xl bg-[#EF654A] hover:bg-[#e1563b] text-white text-sm font-semibold flex items-center gap-2 shadow-warm-sm transition"
          >
            <Sparkles className="w-4 h-4" />
            Chat with Genie
          </button>
        </div>

        <form onSubmit={handlePromptSubmit} className="mt-5 flex flex-col sm:flex-row gap-2.5">
          <div className="relative flex-1">
            <Search className="w-4 h-4 text-[#6A5F5F] absolute left-3.5 top-3.5" />
            <input
              type="text"
              value={quickPrompt}
              onChange={(e) => setQuickPrompt(e.target.value)}
              placeholder="Ask Genie for dosa, spicy veg under ₹300, or peanut-free meals..."
              aria-label="Ask Genie what you want to eat"
              className="w-full pl-10 pr-4 py-3 rounded-xl bg-[#FFF9F1] border border-[#EBC7BE] text-sm text-[#252323] placeholder:text-[#9A8E8E]"
            />
          </div>
          <button
            type="submit"
            className="px-5 py-3 rounded-xl bg-[#482C42] hover:bg-[#3a2335] text-white text-sm font-semibold flex items-center justify-center gap-2 transition"
          >
            <span>Ask Genie</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        </form>

        {/* Dietary & Safety Shortcuts */}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-[#6A5F5F]">Quick asks:</span>
          {[
            "Suggest spicy dishes",
            "Show Jain-friendly restaurants",
            "Find meals without peanuts",
            "Dinner under ₹300",
          ].map((shortcut) => (
            <button
              key={shortcut}
              type="button"
              onClick={() => onLaunchGeniePrompt(shortcut)}
              className="text-xs px-3 py-1.5 rounded-full bg-[#F7EFE5] hover:bg-[#EBC7BE]/50 border border-[#EBC7BE] text-[#482C42] font-medium transition"
            >
              {shortcut}
            </button>
          ))}
        </div>
      </section>

      {/* Real Status Overview */}
      <section aria-label="Your Food Safety and Order Status" className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <IntelligenceCard
          title="Dietary Preference"
          value={profile.diet.toUpperCase()}
          subtitle={
            profile.default_budget
              ? `${profile.city} • Budget ₹${profile.default_budget}`
              : `${profile.city} • No budget cap set`
          }
          icon={ShieldCheck}
          accent="success"
          onClick={() => onNavigate("safety")}
          actionLabel="Edit Food Safety Profile"
        />

        <IntelligenceCard
          title="Allergen Guardrails"
          value={
            profile.allergens.length > 0
              ? `Avoiding ${profile.allergens.join(", ")}`
              : "No Allergens Set"
          }
          subtitle={
            profile.allergens.length > 0
              ? "Dishes with these allergens are blocked automatically"
              : "Add allergens if you have any food sensitivities"
          }
          icon={ShieldAlert}
          accent={profile.allergens.length > 0 ? "warning" : "default"}
          onClick={() => onNavigate("safety")}
          actionLabel="Manage Allergens"
        />

        <IntelligenceCard
          title="Your Cart"
          value={
            cart && cart.item_count > 0
              ? `${cart.item_count} item(s) • ₹${cart.total.toFixed(2)}`
              : "Empty Cart"
          }
          subtitle={
            cart && cart.estimated_eta_minutes
              ? `Estimated delivery ~${cart.estimated_eta_minutes} mins`
              : "Select dishes from Genie or Restaurants"
          }
          icon={ShoppingBag}
          accent={cart && cart.item_count > 0 ? "coral" : "default"}
          onClick={() => onNavigate("cart")}
          actionLabel="View Cart & Checkout"
        />

        <IntelligenceCard
          title="Recent Order"
          value={latestOrder ? latestOrder.status : "No Orders Yet"}
          subtitle={
            latestOrder
              ? `${activeOrders.length} active • ₹${latestOrder.total.toFixed(2)}`
              : "Place an order to track live delivery stages"
          }
          icon={PackageCheck}
          accent={activeOrders.length > 0 ? "plum" : "default"}
          onClick={() => onNavigate("orders")}
          actionLabel="View Order History"
        />
      </section>

      {/* Cuisines Available in Your City */}
      {cuisines.length > 0 && (
        <section className="rounded-2xl bg-white border border-[#EBC7BE] p-5 shadow-warm-sm space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-display text-base font-bold text-[#252323]">
              Cuisines in {profile.city}
            </h3>
            <button
              type="button"
              onClick={() => onNavigate("restaurants")}
              className="text-xs font-semibold text-[#EF654A] hover:underline flex items-center gap-1"
            >
              <Compass className="w-3.5 h-3.5" />
              Browse all ({restaurants.length})
            </button>
          </div>
          <div className="flex flex-wrap gap-2">
            {cuisines.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => onSelectCuisine(c)}
                className="px-4 py-2 rounded-xl bg-[#F7EFE5] hover:bg-[#EF654A] hover:text-white border border-[#EBC7BE] text-xs font-semibold text-[#252323] transition"
              >
                {c}
              </button>
            ))}
          </div>
        </section>
      )}

      {/* Safe Dishes From Open Local Restaurants */}
      {featuredDishes.length > 0 && (
        <section className="rounded-2xl bg-white border border-[#EBC7BE] p-5 shadow-warm-sm space-y-3">
          <div className="flex items-center justify-between">
            <div>
              <h3 className="font-display text-base font-bold text-[#252323]">
                Safe Picks from {featuredDishes[0].restaurantName}
              </h3>
              <p className="text-xs text-[#6A5F5F]">
                Verified for your {profile.diet} preference in {profile.city}
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate("restaurants")}
              className="text-xs font-semibold text-[#482C42] hover:underline"
            >
              See more menus →
            </button>
          </div>

          {toast && (
            <div className="px-3 py-2 rounded-xl bg-[#27845B]/10 border border-[#27845B]/30 text-[#27845B] text-xs font-medium">
              {toast}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {featuredDishes.map((d) => (
              <div
                key={d.id}
                className="p-3.5 rounded-xl bg-[#FFF9F1] border border-[#EBC7BE] flex items-center justify-between gap-3"
              >
                <div className="min-w-0">
                  <p className="font-display text-sm font-bold text-[#252323] truncate">
                    {d.name}
                  </p>
                  <p className="text-xs text-[#6A5F5F]">
                    ₹{d.price} • Spice {d.spice_level}/5 • {d.prep_minutes}m prep
                  </p>
                </div>
                <button
                  type="button"
                  disabled={addingId === d.id}
                  onClick={() => handleQuickAdd(d)}
                  className="shrink-0 px-3 py-1.5 rounded-lg bg-[#EF654A] hover:bg-[#e1563b] text-white text-xs font-semibold transition disabled:opacity-50"
                >
                  {addingId === d.id ? "Adding..." : "+ Add"}
                </button>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
};
