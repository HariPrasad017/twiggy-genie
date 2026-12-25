import { useCallback, useEffect, useState } from "react";
import { ApiError, getCart, getProfile, listOrders } from "./api/client";
import { AppShell } from "./components/AppShell";
import { AuthPanel } from "./components/AuthPanel";
import { CartPanel } from "./components/CartPanel";
import { GenieChat } from "./components/GenieChat";
import { OrdersPanel } from "./components/OrdersPanel";
import { OverviewDashboard } from "./components/OverviewDashboard";
import { RestaurantExplorer } from "./components/RestaurantExplorer";
import { SafetyProfileCard } from "./components/SafetyProfileCard";
import { NavSection } from "./components/SidebarNavigation";
import { LoadingState } from "./components/ui/LoadingState";
import { ConversationProvider } from "./context/ConversationContext";
import { Cart, Order, UserProfile } from "./types";

const TOKEN_STORAGE_KEY = "twiggy_genie_token";

export default function App() {
  const [token, setToken] = useState<string | null>(() =>
    localStorage.getItem(TOKEN_STORAGE_KEY)
  );
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [cart, setCart] = useState<Cart | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [activeSection, setActiveSection] = useState<NavSection>("overview");
  const [pendingGeniePrompt, setPendingGeniePrompt] = useState<string | null>(null);
  const [explorerCuisine, setExplorerCuisine] = useState<string>("");
  const [sessionNotice, setSessionNotice] = useState<string>("");

  const handleAuth = (newToken: string) => {
    localStorage.setItem(TOKEN_STORAGE_KEY, newToken);
    setSessionNotice("");
    setToken(newToken);
  };

  const handleLogout = (notice = "") => {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setProfile(null);
    setCart(null);
    setOrders([]);
    setActiveSection("overview");
    if (notice) setSessionNotice(notice);
  };

  const refreshAll = useCallback(async () => {
    if (!token) return;
    try {
      const [p, c, o] = await Promise.all([
        getProfile(token),
        getCart(token),
        listOrders(token),
      ]);
      setProfile(p);
      setCart(c);
      setOrders(o);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        handleLogout("Your session expired. Please sign in again.");
      } else {
        handleLogout("Could not load your session. Please sign in again.");
      }
    }
  }, [token]);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  // Poll active orders every 5s to reflect background simulator transitions
  useEffect(() => {
    if (!token) return;
    const hasActive = orders.some((o) =>
      ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY"].includes(o.status)
    );
    if (!hasActive) return;
    const timer = setInterval(async () => {
      try {
        const latest = await listOrders(token);
        setOrders(latest);
      } catch {
        // ignore transient polling failure
      }
    }, 5000);
    return () => clearInterval(timer);
  }, [token, orders]);

  const hasResetToken = new URLSearchParams(window.location.search).has("reset_token");

  if (!token || hasResetToken) {
    return <AuthPanel onAuth={handleAuth} sessionNotice={sessionNotice} />;
  }

  if (!profile) {
    return (
      <div className="min-h-screen bg-[#FFF9F1] flex items-center justify-center">
        <LoadingState label="Preparing your Twiggy Genie companion..." />
      </div>
    );
  }

  const activeOrdersCount = orders.filter((o) =>
    ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY"].includes(o.status)
  ).length;

  const showRightCockpit =
    activeSection === "overview" ||
    activeSection === "assistant" ||
    activeSection === "restaurants";

  const rightPanel = showRightCockpit ? (
    <CartPanel
      token={token}
      cart={cart}
      budgetLimit={profile.default_budget}
      onCartChanged={refreshAll}
      onOrderPlaced={() => {
        refreshAll();
        setActiveSection("orders");
      }}
    />
  ) : undefined;

  return (
    <ConversationProvider
      token={token}
      onCartOrOrderChanged={refreshAll}
      onOrderingModeChanged={(mode) => {
        setProfile((prev) => (prev ? { ...prev, ordering_mode: mode } : prev));
        refreshAll();
      }}
    >
      <AppShell
        profile={profile}
        activeSection={activeSection}
        onSelectSection={setActiveSection}
        cartCount={cart?.item_count || 0}
        activeOrdersCount={activeOrdersCount}
        onLogout={() => handleLogout()}
        rightPanel={rightPanel}
      >
      {activeSection === "overview" && (
        <OverviewDashboard
          token={token}
          profile={profile}
          cart={cart}
          orders={orders}
          onNavigate={setActiveSection}
          onLaunchGeniePrompt={(prompt) => {
            setPendingGeniePrompt(prompt);
            setActiveSection("assistant");
          }}
          onSelectCuisine={(c) => {
            setExplorerCuisine(c);
            setActiveSection("restaurants");
          }}
          onCartUpdated={refreshAll}
        />
      )}

      {activeSection === "assistant" && (
        <GenieChat
          token={token}
          orderingMode={profile.ordering_mode || "individual"}
          onOrderingModeChanged={(mode) => {
            setProfile((prev) => (prev ? { ...prev, ordering_mode: mode } : prev));
            refreshAll();
          }}
          onCartOrOrderChanged={refreshAll}
          initialPrompt={pendingGeniePrompt}
          onConsumeInitialPrompt={() => setPendingGeniePrompt(null)}
        />
      )}

      {activeSection === "restaurants" && (
        <RestaurantExplorer
          token={token}
          city={profile.city}
          initialCuisine={explorerCuisine}
          onCartUpdated={refreshAll}
        />
      )}

      {activeSection === "cart" && (
        <div className="max-w-2xl">
          <CartPanel
            token={token}
            cart={cart}
            budgetLimit={profile.default_budget}
            onCartChanged={refreshAll}
            onOrderPlaced={() => {
              refreshAll();
              setActiveSection("orders");
            }}
          />
        </div>
      )}

      {activeSection === "orders" && (
        <OrdersPanel token={token} orders={orders} onRefresh={refreshAll} />
      )}

      {activeSection === "safety" && (
        <SafetyProfileCard
          token={token}
          profile={profile}
          onSaved={(updated) => {
            setProfile(updated);
            refreshAll();
          }}
        />
      )}
      </AppShell>
    </ConversationProvider>
  );
}
