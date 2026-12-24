import React from "react";
import { LogOut, MapPin, Menu, Shield } from "lucide-react";
import { UserProfile } from "../types";
import { StatusIndicator } from "./ui/StatusIndicator";
import { ThemeToggle } from "./ui/ThemeToggle";

interface TopBarProps {
  profile: UserProfile;
  sectionTitle: string;
  onOpenMobileNav: () => void;
  onOpenSafety: () => void;
  onLogout: () => void;
}

export const TopBar: React.FC<TopBarProps> = ({
  profile,
  sectionTitle,
  onOpenMobileNav,
  onOpenSafety,
  onLogout,
}) => {
  return (
    <header className="h-16 bg-white border-b border-[#EBC7BE] px-4 lg:px-6 flex items-center justify-between gap-3 shrink-0">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onOpenMobileNav}
          aria-label="Open navigation"
          className="lg:hidden p-2 rounded-xl bg-[#F7EFE5] border border-[#EBC7BE] text-[#252323]"
        >
          <Menu className="w-4 h-4" />
        </button>
        <div className="min-w-0">
          <h2 className="font-display text-sm sm:text-base font-bold text-[#252323] truncate">
            {sectionTitle}
          </h2>
          <p className="text-xs text-[#6A5F5F] hidden sm:flex items-center gap-1 truncate">
            <MapPin className="w-3.5 h-3.5 text-[#EF654A]" />
            <span className="font-medium text-[#252323]">{profile.city}</span>
            <span>•</span>
            <span className="truncate">{profile.delivery_address}</span>
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2 shrink-0">
        <button
          type="button"
          onClick={onOpenSafety}
          className="hidden md:inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[#FFF9F1] border border-[#EBC7BE] hover:border-[#EF654A] text-xs font-medium text-[#252323] transition"
        >
          <Shield className="w-3.5 h-3.5 text-[#27845B]" />
          <span className="capitalize">{profile.diet}</span>
          {profile.allergens.length > 0 && (
            <span className="text-[#C64A4A]">
              • No {profile.allergens.join(", ")}
            </span>
          )}
        </button>

        <ThemeToggle />

        <StatusIndicator
          tone="plum"
          label={profile.name.split(" ")[0] || "Guest"}
          className="hidden sm:inline-flex"
        />

        <button
          type="button"
          onClick={onLogout}
          className="px-3 py-1.5 rounded-xl bg-[#F7EFE5] border border-[#EBC7BE] hover:border-[#C64A4A] text-xs font-medium text-[#482C42] hover:text-[#C64A4A] flex items-center gap-1.5 transition"
        >
          <LogOut className="w-3.5 h-3.5" />
          <span className="hidden sm:inline">Sign Out</span>
        </button>
      </div>
    </header>
  );
};
