import React, { useState } from "react";
import { UserProfile } from "../types";
import { NavSection, SidebarNavigation } from "./SidebarNavigation";
import { TopBar } from "./TopBar";

interface AppShellProps {
  profile: UserProfile;
  activeSection: NavSection;
  onSelectSection: (section: NavSection) => void;
  cartCount: number;
  activeOrdersCount: number;
  onLogout: () => void;
  rightPanel?: React.ReactNode;
  children: React.ReactNode;
}

const SECTION_TITLES: Record<NavSection, string> = {
  overview: "Welcome to Twiggy Genie",
  assistant: "Genie Assistant",
  restaurants: "Discover Restaurants",
  cart: "My Cart & Checkout",
  orders: "Your Orders",
  safety: "Food Safety Profile",
};

export const AppShell: React.FC<AppShellProps> = ({
  profile,
  activeSection,
  onSelectSection,
  cartCount,
  activeOrdersCount,
  onLogout,
  rightPanel,
  children,
}) => {
  const [mobileOpen, setMobileOpen] = useState(false);

  return (
    <div className="min-h-screen bg-[#FFF9F1] text-[#252323] flex">
      <SidebarNavigation
        active={activeSection}
        onSelect={onSelectSection}
        cartCount={cartCount}
        activeOrdersCount={activeOrdersCount}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex-1 flex flex-col min-w-0">
        <TopBar
          profile={profile}
          sectionTitle={SECTION_TITLES[activeSection]}
          onOpenMobileNav={() => setMobileOpen(true)}
          onOpenSafety={() => onSelectSection("safety")}
          onLogout={onLogout}
        />

        <main className="flex-1 p-4 lg:p-6 overflow-y-auto">
          <div className="max-w-[1440px] mx-auto grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
            <div className={rightPanel ? "xl:col-span-8 min-w-0" : "xl:col-span-12 min-w-0"}>
              <div className="animate-gentle-in">{children}</div>
            </div>
            {rightPanel && (
              <aside className="xl:col-span-4 space-y-5 xl:sticky xl:top-6">
                {rightPanel}
              </aside>
            )}
          </div>
        </main>
      </div>
    </div>
  );
};
