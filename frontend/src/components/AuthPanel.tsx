import React, { useEffect, useState } from "react";
import { ArrowLeft, CheckCircle2, Lock, Mail, ShieldCheck, Sparkles, Utensils } from "lucide-react";
import {
  createDemoToken,
  forgotPassword,
  login,
  resetPassword,
  signup,
  validateResetToken,
} from "../api/client";
import { DietType } from "../types";
import { PasswordInput } from "./ui/PasswordInput";
import { ThemeToggle } from "./ui/ThemeToggle";

interface AuthPanelProps {
  onAuth: (token: string) => void;
  sessionNotice?: string;
}

type AuthMode = "login" | "signup" | "forgot" | "reset";

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const DIETS: Array<{ value: DietType; label: string }> = [
  { value: "veg", label: "Vegetarian" },
  { value: "nonveg", label: "Non-Vegetarian" },
  { value: "jain", label: "Jain" },
  { value: "eggetarian", label: "Eggetarian" },
];
const ALLERGENS = ["peanut", "dairy", "gluten", "soy", "shellfish", "egg", "tree_nut"];

export const AuthPanel: React.FC<AuthPanelProps> = ({ onAuth, sessionNotice }) => {
  const [mode, setMode] = useState<AuthMode>("login");
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [diet, setDiet] = useState<DietType>("veg");
  const [city, setCity] = useState("Bengaluru");
  const [selectedAllergens, setSelectedAllergens] = useState<string[]>([]);
  const [budget, setBudget] = useState("500");

  // Password reset state
  const [resetToken, setResetToken] = useState<string>("");
  const [validatingToken, setValidatingToken] = useState(false);
  const [tokenValid, setTokenValid] = useState<boolean | null>(null);
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");

  const [error, setError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");
  const [loading, setLoading] = useState(false);

  // Detect ?reset_token=... on mount and validate it against the backend
  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    if (!params.has("reset_token")) return;
    const urlToken = (params.get("reset_token") || "").trim();
    setMode("reset");
    setResetToken(urlToken);
    setSuccessMsg("");
    if (!urlToken) {
      setTokenValid(false);
      setValidatingToken(false);
      setError("This password reset link is invalid or incomplete.");
      return;
    }
    setValidatingToken(true);
    setTokenValid(null);
    setError("");
    validateResetToken(urlToken)
      .then(() => setTokenValid(true))
      .catch((err) => {
        setTokenValid(false);
        setError(err instanceof Error ? err.message : "This password reset link is invalid.");
      })
      .finally(() => setValidatingToken(false));
  }, []);

  const clearResetFromUrl = () => {
    const url = new URL(window.location.href);
    if (url.searchParams.has("reset_token")) {
      url.searchParams.delete("reset_token");
      window.history.replaceState({}, document.title, url.pathname + url.search);
    }
  };

  const switchMode = (next: AuthMode) => {
    setMode(next);
    setError("");
    setSuccessMsg("");
    if (next === "login" || next === "signup" || next === "forgot") {
      clearResetFromUrl();
    }
  };

  const toggleAllergen = (a: string) => {
    setSelectedAllergens((prev) =>
      prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]
    );
  };

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;

    const trimmedEmail = email.trim();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(trimmedEmail)) {
      setError("Please enter a valid email address (for example, name@example.com).");
      return;
    }
    if (mode === "signup" && !name.trim()) {
      setError("Please enter your full name.");
      return;
    }
    if (password.length < 6) {
      setError("Password must be at least 6 characters long.");
      return;
    }
    if (mode === "signup" && password !== confirmPassword) {
      setError("Password and confirm password do not match.");
      return;
    }
    if (mode === "signup" && budget && Number(budget) <= 0) {
      setError("Default budget must be greater than ₹0.");
      return;
    }

    setError("");
    setSuccessMsg("");
    setLoading(true);
    try {
      if (mode === "login") {
        const res = await login({ email: trimmedEmail, password });
        onAuth(res.access_token);
      } else {
        const res = await signup({
          email: trimmedEmail,
          name: name.trim(),
          password,
          diet,
          allergens: selectedAllergens,
          city,
          default_budget: budget ? Number(budget) : undefined,
        });
        onAuth(res.access_token);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed. Please try again.");
    } finally {
      setLoading(false);
    }
  };

  const handleForgotSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    const trimmedEmail = email.trim();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(trimmedEmail)) {
      setError("Please enter a valid email address.");
      return;
    }
    setError("");
    setSuccessMsg("");
    setLoading(true);
    try {
      const res = await forgotPassword(trimmedEmail);
      setSuccessMsg(res.message);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not process password reset request.");
    } finally {
      setLoading(false);
    }
  };

  const handleResetSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (loading) return;
    if (newPassword.length < 6) {
      setError("Password must be at least 6 characters long.");
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setError("New password and confirm password do not match.");
      return;
    }
    setError("");
    setSuccessMsg("");
    setLoading(true);
    try {
      const res = await resetPassword({
        token: resetToken,
        new_password: newPassword,
        confirm_password: confirmNewPassword,
      });
      setSuccessMsg(res.message);
      setNewPassword("");
      setConfirmNewPassword("");
      setPassword("");
      clearResetFromUrl();
      setTokenValid(null);
      setTimeout(() => setMode("login"), 1200);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset password.");
    } finally {
      setLoading(false);
    }
  };

  const handleQuickDemo = async () => {
    if (loading) return;
    setError("");
    setLoading(true);
    try {
      const res = await createDemoToken({
        diet,
        allergens: selectedAllergens,
        city,
        budget: budget ? Number(budget) : 500,
      });
      onAuth(res.token);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start guest session.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#FFF9F1] text-[#252323] grid grid-cols-1 lg:grid-cols-12 relative">
      {/* Theme Toggle on Auth Screen */}
      <div className="absolute top-4 right-4 z-20">
        <ThemeToggle />
      </div>

      {/* Left Welcoming Culinary Companion Showcase */}
      <div className="lg:col-span-7 bg-[#F7EFE5] border-b lg:border-b-0 lg:border-r border-[#EBC7BE] p-8 sm:p-12 lg:p-16 flex flex-col justify-between">
        <div className="flex items-center gap-3">
          <div className="w-11 h-11 rounded-2xl bg-[#EF654A] text-white flex items-center justify-center shadow-warm-sm">
            <Utensils className="w-5 h-5" />
          </div>
          <div>
            <span className="font-display font-bold text-xl text-[#252323] tracking-tight">
              Twiggy Genie
            </span>
            <p className="font-ui text-xs text-[#482C42] font-medium">
              Your Intelligent Food Companion
            </p>
          </div>
        </div>

        <div className="my-10 lg:my-0 max-w-xl space-y-6">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-white border border-[#EBC7BE] text-xs font-medium text-[#482C42] shadow-warm-sm">
            <Sparkles className="w-3.5 h-3.5 text-[#EF654A]" />
            Dietary-Aware AI Concierge • Powered by MCP
          </div>

          <h1 className="font-display text-3xl sm:text-5xl font-extrabold text-[#252323] leading-[1.12] tracking-tight">
            Delicious meals, matched safely to your table.
          </h1>

          <p className="text-base sm:text-lg text-[#5E5454] leading-relaxed">
            Tell Genie what you are craving in plain English. We check every restaurant, menu, allergen, and budget rule before you confirm a single bite.
          </p>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5 pt-2">
            <div className="p-4 rounded-2xl bg-white border border-[#EBC7BE]/80 shadow-warm-sm space-y-1.5">
              <CheckCircle2 className="w-5 h-5 text-[#27845B]" />
              <h3 className="font-display text-sm font-bold text-[#252323]">
                Personalised Diets
              </h3>
              <p className="text-xs text-[#6A5F5F] leading-relaxed">
                Veg, Jain, Eggetarian, and Non-Veg preferences verified on every dish.
              </p>
            </div>

            <div className="p-4 rounded-2xl bg-white border border-[#EBC7BE]/80 shadow-warm-sm space-y-1.5">
              <ShieldCheck className="w-5 h-5 text-[#EF654A]" />
              <h3 className="font-display text-sm font-bold text-[#252323]">
                Allergen Protection
              </h3>
              <p className="text-xs text-[#6A5F5F] leading-relaxed">
                Restricted allergens are blocked automatically across menus and carts.
              </p>
            </div>

            <div className="p-4 rounded-2xl bg-white border border-[#EBC7BE]/80 shadow-warm-sm space-y-1.5">
              <Lock className="w-5 h-5 text-[#482C42]" />
              <h3 className="font-display text-sm font-bold text-[#252323]">
                You Confirm First
              </h3>
              <p className="text-xs text-[#6A5F5F] leading-relaxed">
                Genie recommends and previews totals—nothing is ordered without your approval.
              </p>
            </div>
          </div>
        </div>

        <div className="text-xs text-[#6A5F5F] font-ui">
          Serving 120 restaurants and 3,000 dishes across Bengaluru, Mumbai, Delhi, Hyderabad, Chennai &amp; Pune.
        </div>
      </div>

      {/* Right Authentication Card */}
      <div className="lg:col-span-5 flex items-center justify-center p-6 sm:p-10 lg:p-12 bg-[#FFF9F1]">
        <div className="w-full max-w-md bg-white border border-[#EBC7BE] rounded-3xl p-6 sm:p-8 shadow-warm-md">
          {mode === "forgot" && (
            <div className="space-y-4">
              <button
                type="button"
                onClick={() => switchMode("login")}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#482C42] hover:text-[#EF654A]"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                Back to Sign In
              </button>

              <div>
                <h2 className="font-display text-2xl font-bold text-[#252323]">
                  Reset your password
                </h2>
                <p className="text-xs text-[#6A5F5F] mt-1">
                  Enter the email address linked to your account and we will send password reset instructions.
                </p>
              </div>

              {error && (
                <div role="alert" className="p-3 rounded-xl bg-[#C64A4A]/10 border border-[#C64A4A]/30 text-[#C64A4A] text-xs font-medium">
                  {error}
                </div>
              )}
              {successMsg && (
                <div role="status" className="p-3 rounded-xl bg-[#27845B]/10 border border-[#27845B]/30 text-[#27845B] text-xs font-medium flex items-start gap-2">
                  <Mail className="w-4 h-4 shrink-0 mt-0.5" />
                  <span>{successMsg}</span>
                </div>
              )}

              <form onSubmit={handleForgotSubmit} noValidate className="space-y-4">
                <div>
                  <label className="block text-xs font-semibold text-[#252323] mb-1.5">
                    Email Address
                  </label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="w-full px-3.5 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323] placeholder:text-[#9A8E8E]"
                  />
                </div>
                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-3 rounded-xl bg-[#EF654A] hover:bg-[#e1563b] text-white font-semibold text-sm shadow-warm-sm transition disabled:opacity-50"
                >
                  {loading ? "Sending..." : "Send Reset Link"}
                </button>
              </form>
            </div>
          )}

          {mode === "reset" && (
            <div className="space-y-4">
              <button
                type="button"
                onClick={() => switchMode("login")}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#482C42] hover:text-[#EF654A]"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                Back to Sign In
              </button>

              {validatingToken && (
                <div className="py-4 space-y-2">
                  <h2 className="font-display text-2xl font-bold text-[#252323]">
                    Verifying reset link
                  </h2>
                  <p className="text-xs text-[#6A5F5F]">
                    Please wait while we validate your password reset token...
                  </p>
                </div>
              )}

              {!validatingToken && tokenValid === false && (
                <div className="space-y-4">
                  <div>
                    <h2 className="font-display text-2xl font-bold text-[#252323]">
                      Reset link unavailable
                    </h2>
                    <p className="text-xs text-[#6A5F5F] mt-1">
                      This password reset link could not be verified.
                    </p>
                  </div>

                  {error && (
                    <div role="alert" className="p-3 rounded-xl bg-[#C64A4A]/10 border border-[#C64A4A]/30 text-[#C64A4A] text-xs font-medium">
                      {error}
                    </div>
                  )}

                  <button
                    type="button"
                    onClick={() => switchMode("forgot")}
                    className="w-full py-3 rounded-xl bg-[#EF654A] hover:bg-[#e1563b] text-white font-semibold text-sm shadow-warm-sm transition"
                  >
                    Back to Forgot Password
                  </button>
                </div>
              )}

              {!validatingToken && tokenValid !== false && (
                <>
                  <div>
                    <h2 className="font-display text-2xl font-bold text-[#252323]">
                      Choose a new password
                    </h2>
                    <p className="text-xs text-[#6A5F5F] mt-1">
                      Your new password must be at least 6 characters long.
                    </p>
                  </div>

                  {error && (
                    <div role="alert" className="p-3 rounded-xl bg-[#C64A4A]/10 border border-[#C64A4A]/30 text-[#C64A4A] text-xs font-medium">
                      {error}
                    </div>
                  )}

                  {successMsg && (
                    <div role="status" className="p-3 rounded-xl bg-[#27845B]/10 border border-[#27845B]/30 text-[#27845B] text-xs font-medium">
                      {successMsg}
                    </div>
                  )}

                  {tokenValid && !successMsg && (
                    <form onSubmit={handleResetSubmit} noValidate className="space-y-4">
                      <div>
                        <label className="block text-xs font-semibold text-[#252323] mb-1.5">
                          New Password
                        </label>
                        <PasswordInput
                          required
                          minLength={6}
                          value={newPassword}
                          onChange={setNewPassword}
                          placeholder="At least 6 characters"
                          autoComplete="new-password"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-[#252323] mb-1.5">
                          Confirm New Password
                        </label>
                        <PasswordInput
                          required
                          minLength={6}
                          value={confirmNewPassword}
                          onChange={setConfirmNewPassword}
                          placeholder="Re-enter new password"
                          autoComplete="new-password"
                        />
                      </div>
                      <button
                        type="submit"
                        disabled={loading}
                        className="w-full py-3 rounded-xl bg-[#EF654A] hover:bg-[#e1563b] text-white font-semibold text-sm shadow-warm-sm transition disabled:opacity-50"
                      >
                        {loading ? "Updating Password..." : "Reset Password"}
                      </button>
                    </form>
                  )}
                </>
              )}
            </div>
          )}

          {(mode === "login" || mode === "signup") && (
            <>
              <div className="mb-5">
                <h2 className="font-display text-2xl font-bold text-[#252323]">
                  {mode === "login" ? "Welcome back" : "Create your account"}
                </h2>
                <p className="text-xs text-[#6A5F5F] mt-1">
                  {mode === "login"
                    ? "Sign in to access your personalised food companion and saved preferences."
                    : "Set your dietary preferences once so Genie can keep every meal safe."}
                </p>
              </div>

              {sessionNotice && (
                <div role="status" className="mb-4 p-3 rounded-xl bg-[#F4B544]/15 border border-[#F4B544]/40 text-[#8F600D] text-xs">
                  {sessionNotice}
                </div>
              )}

              {successMsg && (
                <div role="status" className="mb-4 p-3 rounded-xl bg-[#27845B]/10 border border-[#27845B]/30 text-[#27845B] text-xs font-medium">
                  {successMsg}
                </div>
              )}

              <div className="flex rounded-xl bg-[#F7EFE5] border border-[#EBC7BE] p-1 mb-5">
                <button
                  type="button"
                  onClick={() => switchMode("login")}
                  className={`flex-1 py-2 text-xs font-semibold rounded-lg transition ${
                    mode === "login"
                      ? "bg-white text-[#252323] shadow-warm-sm"
                      : "text-[#6A5F5F] hover:text-[#252323]"
                  }`}
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={() => switchMode("signup")}
                  className={`flex-1 py-2 text-xs font-semibold rounded-lg transition ${
                    mode === "signup"
                      ? "bg-white text-[#252323] shadow-warm-sm"
                      : "text-[#6A5F5F] hover:text-[#252323]"
                  }`}
                >
                  Create Account
                </button>
              </div>

              {error && (
                <div role="alert" className="mb-4 p-3 rounded-xl bg-[#C64A4A]/10 border border-[#C64A4A]/30 text-[#C64A4A] text-xs font-medium">
                  {error}
                </div>
              )}

              <form onSubmit={handleAuthSubmit} noValidate className="space-y-4">
                {mode === "signup" && (
                  <div>
                    <label className="block text-xs font-semibold text-[#252323] mb-1.5">
                      Full Name
                    </label>
                    <input
                      type="text"
                      required
                      value={name}
                      onChange={(e) => setName(e.target.value)}
                      placeholder="e.g. Aarav Sharma"
                      className="w-full px-3.5 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323] placeholder:text-[#9A8E8E]"
                    />
                  </div>
                )}

                <div>
                  <label className="block text-xs font-semibold text-[#252323] mb-1.5">
                    Email Address
                  </label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="w-full px-3.5 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323] placeholder:text-[#9A8E8E]"
                  />
                </div>

                <div>
                  <div className="flex items-center justify-between mb-1.5">
                    <label className="block text-xs font-semibold text-[#252323]">
                      Password
                    </label>
                    {mode === "login" && (
                      <button
                        type="button"
                        onClick={() => switchMode("forgot")}
                        className="text-xs font-semibold text-[#EF654A] hover:underline"
                      >
                        Forgot Password?
                      </button>
                    )}
                  </div>
                  <PasswordInput
                    required
                    minLength={6}
                    value={password}
                    onChange={setPassword}
                    placeholder="At least 6 characters"
                    autoComplete={mode === "login" ? "current-password" : "new-password"}
                  />
                </div>

                {mode === "signup" && (
                  <>
                    <div>
                      <label className="block text-xs font-semibold text-[#252323] mb-1.5">
                        Confirm Password
                      </label>
                      <PasswordInput
                        required
                        minLength={6}
                        value={confirmPassword}
                        onChange={setConfirmPassword}
                        placeholder="Re-enter your password"
                        autoComplete="new-password"
                      />
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="block text-xs font-semibold text-[#252323] mb-1.5">
                          City
                        </label>
                        <select
                          value={city}
                          onChange={(e) => setCity(e.target.value)}
                          className="w-full px-3 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323]"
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
                          Dietary Preference
                        </label>
                        <select
                          value={diet}
                          onChange={(e) => setDiet(e.target.value as DietType)}
                          className="w-full px-3 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323]"
                        >
                          {DIETS.map((d) => (
                            <option key={d.value} value={d.value}>
                              {d.label}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-[#252323] mb-1.5">
                        Typical Meal Budget (₹)
                      </label>
                      <input
                        type="number"
                        min={1}
                        value={budget}
                        onChange={(e) => setBudget(e.target.value)}
                        className="w-full px-3.5 py-2.5 bg-[#FFF9F1] border border-[#EBC7BE] rounded-xl text-sm text-[#252323]"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-semibold text-[#252323] mb-1.5">
                        Allergens to Avoid (optional)
                      </label>
                      <div className="flex flex-wrap gap-1.5">
                        {ALLERGENS.map((a) => {
                          const active = selectedAllergens.includes(a);
                          return (
                            <button
                              type="button"
                              key={a}
                              onClick={() => toggleAllergen(a)}
                              className={`px-2.5 py-1 rounded-full text-xs font-medium border transition ${
                                active
                                  ? "bg-[#C64A4A] text-white border-[#C64A4A]"
                                  : "bg-[#FFF9F1] text-[#5E5454] border-[#EBC7BE] hover:border-[#EF654A]"
                              }`}
                            >
                              {a.replace("_", " ")}
                            </button>
                          );
                        })}
                      </div>
                    </div>
                  </>
                )}

                <button
                  type="submit"
                  disabled={loading}
                  className="w-full py-3 rounded-xl bg-[#EF654A] hover:bg-[#e1563b] text-white font-semibold text-sm shadow-warm-sm transition disabled:opacity-50"
                >
                  {loading
                    ? "Please wait..."
                    : mode === "login"
                    ? "Sign In"
                    : "Create Account"}
                </button>
              </form>

              <div className="mt-6 pt-5 border-t border-[#F7EFE5]">
                <button
                  type="button"
                  onClick={handleQuickDemo}
                  disabled={loading}
                  className="w-full py-2.5 px-4 rounded-xl bg-[#482C42] hover:bg-[#3b2336] text-white text-xs font-semibold flex items-center justify-center gap-2 transition disabled:opacity-50"
                >
                  <Sparkles className="w-4 h-4 text-[#F4B544]" />
                  Try Instant Guest / Evaluation Session ({city} • {diet})
                </button>
                <p className="mt-2 text-[11px] text-[#6A5F5F] text-center">
                  Starts a fresh, isolated session without manual registration.
                </p>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
};
