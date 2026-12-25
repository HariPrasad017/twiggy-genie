import React, { useState } from "react";
import { CheckCircle2, Flame, MapPin, Save, ShieldAlert, ShieldCheck, Wallet } from "lucide-react";
import { updateProfile } from "../api/client";
import { DietType, OrderingModeType, UserProfile } from "../types";
import { StatusIndicator } from "./ui/StatusIndicator";

interface SafetyProfileCardProps {
  token: string;
  profile: UserProfile;
  onSaved: (updated: UserProfile) => void;
}

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS: Array<{ value: DietType; label: string }> = [
  { value: "veg", label: "Vegetarian" },
  { value: "nonveg", label: "Non-Vegetarian" },
  { value: "jain", label: "Jain" },
  { value: "eggetarian", label: "Eggetarian" },
];
const ALLERGENS = ["peanut", "dairy", "gluten", "soy", "shellfish", "egg", "tree_nut"];

export const SafetyProfileCard: React.FC<SafetyProfileCardProps> = ({
  token,
  profile,
  onSaved,
}) => {
  const [name, setName] = useState(profile.name);
  const [diet, setDiet] = useState<DietType>(profile.diet);
  const [orderingMode, setOrderingMode] = useState<OrderingModeType>(
    profile.ordering_mode || "individual"
  );
  const [city, setCity] = useState(profile.city);
  const [address, setAddress] = useState(profile.delivery_address);
  const [budget, setBudget] = useState(
    profile.default_budget ? String(profile.default_budget) : ""
  );
  const [maxSpice, setMaxSpice] = useState<number>(profile.max_spice_level || 5);
  const [allergens, setAllergens] = useState<string[]>(profile.allergens || []);
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<{ tone: "success" | "danger"; text: string } | null>(
    null
  );

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (saving) return;
    setSaving(true);
    setStatusMsg(null);
    try {
      const updated = await updateProfile(token, {
        name: name.trim(),
        diet,
        ordering_mode: orderingMode,
        city,
        delivery_address: address.trim(),
        allergens,
        default_budget: budget ? Number(budget) : null,
        max_spice_level: maxSpice,
      });
      onSaved(updated);
      setStatusMsg({
        tone: "success",
        text: "Your Food Safety Profile has been saved. Genie and all menus are now updated.",
      });
    } catch (err) {
      setStatusMsg({
        tone: "danger",
        text: err instanceof Error ? err.message : "Failed to update profile.",
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Safety Overview Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="rounded-2xl bg-white border border-[#EBC7BE] p-4 shadow-warm-sm space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-[#6A5F5F]">
              Dietary Preference
            </span>
            <ShieldCheck className="w-4 h-4 text-[#27845B]" />
          </div>
          <div className="font-display text-lg font-bold text-[#252323] uppercase">
            {profile.diet}
          </div>
          <StatusIndicator tone="success" label="Active on all searches & carts" />
        </div>

        <div className="rounded-2xl bg-white border border-[#EBC7BE] p-4 shadow-warm-sm space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-[#6A5F5F]">
              Allergen Exclusions
            </span>
            <ShieldAlert className="w-4 h-4 text-[#C88925]" />
          </div>
          <div className="font-display text-lg font-bold text-[#252323]">
            {profile.allergens.length > 0 ? profile.allergens.join(", ") : "None Set"}
          </div>
          <StatusIndicator
            tone={profile.allergens.length > 0 ? "warning" : "neutral"}
            label={
              profile.allergens.length > 0
                ? "Automatically blocked"
                : "No allergens selected"
            }
          />
        </div>

        <div className="rounded-2xl bg-white border border-[#EBC7BE] p-4 shadow-warm-sm space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wider text-[#6A5F5F]">
              Budget &amp; City
            </span>
            <Wallet className="w-4 h-4 text-[#EF654A]" />
          </div>
          <div className="font-display text-lg font-bold text-[#252323]">
            {profile.default_budget ? `₹${profile.default_budget}` : "No Limit"} • {profile.city}
          </div>
          <StatusIndicator
            tone={profile.default_budget ? "coral" : "neutral"}
            label={profile.default_budget ? "Budget warning enabled" : "Optional budget unset"}
          />
        </div>
      </div>

      {/* Editable Form */}
      <form
        onSubmit={handleSave}
        className="rounded-2xl bg-white border border-[#EBC7BE] p-5 sm:p-6 shadow-warm-sm space-y-5"
      >
        <div className="border-b border-[#F7EFE5] pb-4">
          <h3 className="font-display text-lg font-bold text-[#252323]">
            Edit Your Food Safety &amp; Delivery Settings
          </h3>
          <p className="text-xs text-[#6A5F5F] mt-0.5">
            Genie checks these rules on every recommendation, cart addition, and checkout preview.
          </p>
        </div>

        {statusMsg && (
          <div
            role="status"
            className={`p-3 rounded-xl border text-xs font-medium flex items-center gap-2 ${
              statusMsg.tone === "success"
                ? "bg-[#27845B]/10 border-[#27845B]/30 text-[#27845B]"
                : "bg-[#C64A4A]/10 border-[#C64A4A]/30 text-[#C64A4A]"
            }`}
          >
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            <span>{statusMsg.text}</span>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-semibold text-[#252323] mb-1.5">
              Your Name
            </label>
            <input
              type="text"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full px-3.5 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323]"
            />
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#252323] mb-1.5">
              Dietary Preference
            </label>
            <select
              value={diet}
              onChange={(e) => setDiet(e.target.value as DietType)}
              className="w-full px-3.5 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323]"
            >
              {DIETS.map((d) => (
                <option key={d.value} value={d.value}>
                  {d.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#252323] mb-1.5">
              <MapPin className="w-3.5 h-3.5 inline mr-1 text-[#EF654A]" />
              Delivery City
            </label>
            <select
              value={city}
              onChange={(e) => setCity(e.target.value)}
              className="w-full px-3.5 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323]"
            >
              {CITIES.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#252323] mb-1.5">
              Default Meal Budget (₹)
            </label>
            <input
              type="number"
              value={budget}
              onChange={(e) => setBudget(e.target.value)}
              placeholder="Optional (e.g. 500)"
              className="w-full px-3.5 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323]"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-[#252323] mb-1.5">
            Ordering Mode
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
            <button
              type="button"
              onClick={() => setOrderingMode("individual")}
              className={`p-3 rounded-xl border text-left transition ${
                orderingMode === "individual"
                  ? "bg-[#482C42] text-white border-[#482C42]"
                  : "bg-[#FFF9F1] text-[#252323] border-[#EBC7BE] hover:border-[#EF654A]"
              }`}
            >
              <div className="text-xs font-bold">Individual</div>
              <div className={`text-[11px] mt-0.5 ${orderingMode === "individual" ? "text-white/80" : "text-[#6A5F5F]"}`}>
                Uses your saved {profile.diet} preference as a strict filter
              </div>
            </button>
            <button
              type="button"
              onClick={() => setOrderingMode("mixed")}
              className={`p-3 rounded-xl border text-left transition ${
                orderingMode === "mixed"
                  ? "bg-[#482C42] text-white border-[#482C42]"
                  : "bg-[#FFF9F1] text-[#252323] border-[#EBC7BE] hover:border-[#EF654A]"
              }`}
            >
              <div className="text-xs font-bold">Mixed / Family</div>
              <div className={`text-[11px] mt-0.5 ${orderingMode === "mixed" ? "text-white/80" : "text-[#6A5F5F]"}`}>
                Combine VEG, NON-VEG &amp; EGG dishes from the same restaurant
              </div>
            </button>
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-[#252323] mb-1.5">
            Delivery Address
          </label>
          <input
            type="text"
            value={address}
            onChange={(e) => setAddress(e.target.value)}
            className="w-full px-3.5 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323]"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-[#252323] mb-2">
            Allergens to Exclude
          </label>
          <div className="flex flex-wrap gap-2">
            {ALLERGENS.map((a) => {
              const active = allergens.includes(a);
              return (
                <button
                  type="button"
                  key={a}
                  onClick={() => toggleAllergen(a)}
                  className={`px-3 py-1.5 rounded-full text-xs font-semibold border transition ${
                    active
                      ? "bg-[#C64A4A] text-white border-[#C64A4A]"
                      : "bg-[#FFF9F1] text-[#5E5454] border-[#EBC7BE] hover:border-[#EF654A]"
                  }`}
                >
                  {active ? `✕ ${a.replace("_", " ")}` : `+ ${a.replace("_", " ")}`}
                </button>
              );
            })}
          </div>
        </div>

        <div>
          <label className="block text-xs font-semibold text-[#252323] mb-1.5">
            <Flame className="w-3.5 h-3.5 inline mr-1 text-[#C88925]" />
            Max Preferred Spice Level: <span className="text-[#EF654A]">{maxSpice}/5</span>
          </label>
          <input
            type="range"
            min={1}
            max={5}
            value={maxSpice}
            onChange={(e) => setMaxSpice(Number(e.target.value))}
            className="w-full accent-[#EF654A]"
          />
        </div>

        <div className="flex justify-end pt-2 border-t border-[#F7EFE5]">
          <button
            type="submit"
            disabled={saving}
            className="px-5 py-2.5 rounded-xl bg-[#EF654A] hover:bg-[#e1563b] text-white text-sm font-semibold flex items-center gap-2 shadow-warm-sm transition disabled:opacity-50"
          >
            <Save className="w-4 h-4" />
            {saving ? "Saving..." : "Save Settings"}
          </button>
        </div>
      </form>
    </div>
  );
};
