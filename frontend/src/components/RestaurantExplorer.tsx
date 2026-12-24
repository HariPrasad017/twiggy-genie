import React, { useEffect, useState } from "react";
import { ArrowLeft, Compass, Search, Star } from "lucide-react";
import { addToCart, getRestaurantMenu, searchRestaurants } from "../api/client";
import { Dish, Restaurant } from "../types";
import { DishCard } from "./DishCard";
import { RestaurantCard } from "./RestaurantCard";
import { EmptyState } from "./ui/EmptyState";
import { LoadingState } from "./ui/LoadingState";
import { StatusIndicator } from "./ui/StatusIndicator";

interface RestaurantExplorerProps {
  token: string;
  city: string;
  initialCuisine?: string;
  onCartUpdated: () => void;
}

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const CUISINES = [
  "",
  "South Indian",
  "North Indian",
  "Biryani",
  "Chinese",
  "Street Food",
  "Healthy",
  "Seafood",
  "Desserts",
];

export const RestaurantExplorer: React.FC<RestaurantExplorerProps> = ({
  token,
  city,
  initialCuisine = "",
  onCartUpdated,
}) => {
  const [selectedCity, setSelectedCity] = useState(city);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [selectedRest, setSelectedRest] = useState<Restaurant | null>(null);
  const [dishes, setDishes] = useState<Dish[]>([]);
  const [query, setQuery] = useState("");
  const [cuisine, setCuisine] = useState(initialCuisine);
  const [minRating, setMinRating] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [jainOnly, setJainOnly] = useState(false);
  const [onlyOpen, setOnlyOpen] = useState(true);
  const [loading, setLoading] = useState(false);
  const [addingId, setAddingId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ tone: "success" | "danger"; text: string } | null>(null);

  const loadRestaurants = async (targetCity = selectedCity, targetCuisine = cuisine) => {
    setLoading(true);
    setFeedback(null);
    try {
      const data = await searchRestaurants(token, {
        city: targetCity,
        query: query || undefined,
        cuisine: targetCuisine || undefined,
        min_rating: minRating ? Number(minRating) : undefined,
        max_price: maxPrice ? Number(maxPrice) : undefined,
        jain_friendly: jainOnly ? true : undefined,
        only_open: onlyOpen,
        limit: 40,
      });
      setRestaurants(data);
    } catch (err) {
      setFeedback({
        tone: "danger",
        text: err instanceof Error ? err.message : "Failed to load restaurants",
      });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setSelectedCity(city);
    setCuisine(initialCuisine);
    loadRestaurants(city, initialCuisine);
    setSelectedRest(null);
    setDishes([]);
  }, [city, initialCuisine]);

  const openMenu = async (rest: Restaurant) => {
    setSelectedRest(rest);
    setLoading(true);
    setFeedback(null);
    try {
      const menu = await getRestaurantMenu(token, rest.id, false);
      setDishes(menu.dishes);
    } catch (err) {
      setFeedback({
        tone: "danger",
        text: err instanceof Error ? err.message : "Failed to load menu",
      });
    } finally {
      setLoading(false);
    }
  };

  const handleAdd = async (dish: Dish) => {
    setAddingId(dish.id);
    setFeedback(null);
    try {
      await addToCart(token, dish.id, 1);
      setFeedback({ tone: "success", text: `Added ${dish.name} to your cart.` });
      onCartUpdated();
    } catch (err) {
      setFeedback({
        tone: "danger",
        text: err instanceof Error ? err.message : "Could not add item",
      });
    } finally {
      setAddingId(null);
    }
  };

  return (
    <div className="space-y-4">
      {/* Filter Bar */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          loadRestaurants(selectedCity, cuisine);
        }}
        className="rounded-2xl bg-white border border-[#EBC7BE] p-4 shadow-warm-sm flex flex-wrap items-center gap-2.5"
      >
        <div className="relative flex-1 min-w-[180px]">
          <Search className="w-4 h-4 text-[#6A5F5F] absolute left-3 top-2.5" />
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search restaurant or cuisine..."
            aria-label="Search restaurants"
            className="w-full pl-9 pr-3 py-2 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323] placeholder:text-[#9A8E8E]"
          />
        </div>

        <select
          value={selectedCity}
          onChange={(e) => {
            setSelectedCity(e.target.value);
            loadRestaurants(e.target.value, cuisine);
          }}
          aria-label="Select city"
          className="px-3 py-2 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323]"
        >
          {CITIES.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>

        <select
          value={cuisine}
          onChange={(e) => setCuisine(e.target.value)}
          aria-label="Filter by cuisine"
          className="px-3 py-2 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323]"
        >
          <option value="">All Cuisines</option>
          {CUISINES.filter(Boolean).map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>

        <select
          value={minRating}
          onChange={(e) => setMinRating(e.target.value)}
          aria-label="Minimum rating"
          className="px-3 py-2 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323]"
        >
          <option value="">Any Rating</option>
          <option value="4.0">4.0+ Stars</option>
          <option value="4.5">4.5+ Stars</option>
        </select>

        <input
          type="number"
          value={maxPrice}
          onChange={(e) => setMaxPrice(e.target.value)}
          placeholder="Max ₹"
          aria-label="Maximum dish price"
          className="w-24 px-3 py-2 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323] placeholder:text-[#9A8E8E]"
        />

        <label className="inline-flex items-center gap-1.5 text-xs font-medium text-[#482C42] px-2 cursor-pointer">
          <input
            type="checkbox"
            checked={jainOnly}
            onChange={(e) => setJainOnly(e.target.checked)}
            className="accent-[#EF654A]"
          />
          Jain Dishes
        </label>

        <label className="inline-flex items-center gap-1.5 text-xs font-medium text-[#482C42] px-2 cursor-pointer">
          <input
            type="checkbox"
            checked={onlyOpen}
            onChange={(e) => setOnlyOpen(e.target.checked)}
            className="accent-[#EF654A]"
          />
          Open Only
        </label>

        <button
          type="submit"
          className="px-4 py-2 rounded-xl bg-[#EF654A] hover:bg-[#e1563b] text-white text-sm font-semibold transition"
        >
          Apply
        </button>
      </form>

      {feedback && (
        <div
          role="status"
          className={`px-4 py-2.5 rounded-xl border text-xs font-medium ${
            feedback.tone === "success"
              ? "bg-[#27845B]/10 border-[#27845B]/30 text-[#27845B]"
              : "bg-[#C64A4A]/10 border-[#C64A4A]/30 text-[#C64A4A]"
          }`}
        >
          {feedback.text}
        </div>
      )}

      {selectedRest ? (
        <div className="space-y-4">
          <div className="rounded-2xl bg-white border border-[#EBC7BE] p-5 shadow-warm-sm flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1">
              <button
                type="button"
                onClick={() => setSelectedRest(null)}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#EF654A] hover:underline mb-1"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                Back to {selectedCity} restaurants
              </button>
              <h3 className="font-display text-xl font-bold text-[#252323]">
                {selectedRest.name}
              </h3>
              <p className="text-xs text-[#6A5F5F]">
                {selectedRest.cuisine} • {selectedRest.open_hours} • ETA ~
                {selectedRest.estimated_eta_minutes ?? "--"} mins
              </p>
            </div>
            <div className="flex items-center gap-2">
              <StatusIndicator
                tone={selectedRest.is_open ? "success" : "danger"}
                label={selectedRest.is_open ? "Open" : "Closed"}
              />
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#F4B544]/20 border border-[#F4B544]/50 text-xs font-bold text-[#8F600D]">
                <Star className="w-3.5 h-3.5 fill-[#F4B544] text-[#F4B544]" />
                {selectedRest.rating.toFixed(1)}
              </span>
            </div>
          </div>

          {loading ? (
            <LoadingState label="Checking menu dishes against your safety profile..." />
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              {dishes.map((d) => (
                <DishCard
                  key={d.id}
                  dish={d}
                  adding={addingId === d.id}
                  onAdd={handleAdd}
                />
              ))}
            </div>
          )}
        </div>
      ) : loading ? (
        <LoadingState label={`Finding restaurants in ${selectedCity}...`} />
      ) : restaurants.length === 0 ? (
        <EmptyState
          icon={Compass}
          title="No matching restaurants found"
          description="Try adjusting your cuisine, rating, or price filter to see more open restaurants."
        />
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          {restaurants.map((r) => (
            <RestaurantCard key={r.id} restaurant={r} onSelect={openMenu} />
          ))}
        </div>
      )}
    </div>
  );
};
