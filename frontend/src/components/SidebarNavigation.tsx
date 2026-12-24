import React from "react";
import {
  Compass,
  Home,
  PackageCheck,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Utensils,
  X,
} from "lucide-react";

export type NavSection =
  | "overview"
  | "assistant"
  | "restaurants"
  | "cart"
  | "orders"
  | "safety";

interface SidebarNavigationProps {
  active: NavSection;
  onSelect: (section: NavSection) => void;
  cartCount: number;
  activeOrdersCount: number;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const NAV_ITEMS: Array<{
  id: NavSection;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { id: "overview", label: "Overview", icon: Home },
  { id: "assistant", label: "Genie Assistant", icon: Sparkles },
  { id: "restaurants", label: "Discover Restaurants", icon: Compass },
  { id: "cart", label: "My Cart", icon: ShoppingBag },
  { id: "orders", label: "Orders", icon: PackageCheck },
  { id: "safety", label: "Food Safety Profile", icon: ShieldCheck },
];

export const SidebarNavigation: React.FC<SidebarNavigationProps> = ({
  active,
  onSelect,
  cartCount,
  activeOrdersCount,
  mobileOpen,
  onCloseMobile,
}) => {
  const navContent = (
    <div className="flex flex-col h-full bg-[#F7EFE5] border-r border-[#EBC7BE] w-64">
      <div className="px-5 py-4 border-b border-[#EBC7BE] flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-xl bg-[#EF654A] text-white flex items-center justify-center shadow-warm-sm">
            <Utensils className="w-4 h-4" />
          </div>
          <div>
            <div className="font-display font-bold text-sm text-[#252323] leading-tight">
              Twiggy Genie
            </div>
            <div className="font-ui text-[11px] text-[#482C42]">
              Food Companion
            </div>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation"
          className="lg:hidden p-1.5 rounded-lg text-[#6A5F5F] hover:text-[#252323]"
        >
          <X className="w-4 h-4" />
        </button>
      </div>

      <nav aria-label="Primary" className="flex-1 p-3 space-y-1 overflow-y-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = active === item.id;
          const badge =
            item.id === "cart" && cartCount > 0
              ? cartCount
              : item.id === "orders" && activeOrdersCount > 0
              ? activeOrdersCount
              : null;

          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                onSelect(item.id);
                onCloseMobile();
              }}
              aria-current={isActive ? "page" : undefined}
              className={`w-full flex items-center justify-between gap-2.5 px-3.5 py-2.5 rounded-xl text-sm font-medium transition ${
                isActive
                  ? "bg-white text-[#EF654A] border border-[#EBC7BE] shadow-warm-sm font-semibold"
                  : "text-[#482C42] hover:bg-white/60 border border-transparent"
              }`}
            >
              <span className="flex items-center gap-2.5 truncate">
                <Icon className={`w-4 h-4 shrink-0 ${isActive ? "text-[#EF654A]" : "text-[#482C42]"}`} />
                <span className="truncate">{item.label}</span>
              </span>
              {badge !== null && (
                <span
                  className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                    isActive
                      ? "bg-[#EF654A] text-white"
                      : "bg-[#482C42] text-white"
                  }`}
                >
                  {badge}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      <div className="p-4 border-t border-[#EBC7BE]">
        <div className="p-3.5 rounded-2xl bg-white border border-[#EBC7BE] space-y-1 shadow-warm-sm">
          <div className="flex items-center gap-1.5 text-xs font-semibold text-[#27845B]">
            <span className="w-2 h-2 rounded-full bg-[#27845B]" />
            Safety Guardrails Active
          </div>
          <p className="text-[11px] text-[#6A5F5F] leading-relaxed">
            Every dish is checked against your diet, allergens, and budget before checkout.
          </p>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <aside className="hidden lg:block shrink-0">{navContent}</aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-[#252323]/40"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-10 h-full">{navContent}</div>
        </div>
      )}
    </>
  );
};
