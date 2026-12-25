import {
  AppliedFilters,
  Cart,
  ConversationSummary,
  DietType,
  Order,
  OrderPreview,
  PresentationType,
  RecommendedDish,
  Restaurant,
  RestaurantMenu,
  ToolCallTrace,
  UserProfile,
} from "../types";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "").replace(/\/$/, "");

function authHeaders(token: string): Record<string, string> {
  return {
    "Content-Type": "application/json",
    Authorization: `Bearer ${token}`,
  };
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

function formatValidationItem(item: unknown): string {
  if (typeof item === "string") return item;
  if (!item || typeof item !== "object") return "Invalid input.";
  const obj = item as Record<string, unknown>;
  const loc = Array.isArray(obj.loc) ? obj.loc.map(String).join(".") : "";
  const msg = typeof obj.msg === "string" ? obj.msg : "";

  if (loc.includes("email")) return "Please enter a valid email address.";
  if (loc.includes("token")) return "This password reset link is invalid.";
  if (loc.includes("password")) {
    if (msg.toLowerCase().includes("least")) {
      return "Password must be at least 6 characters long.";
    }
    return "Password does not meet requirements.";
  }
  if (loc.includes("name") && msg.toLowerCase().includes("required")) {
    return "Full name is required.";
  }
  if (msg.toLowerCase().includes("field required")) {
    const field = loc.split(".").pop() || "Required field";
    return `${field.replace(/_/g, " ")} is missing.`;
  }
  return msg || "Please check your input and try again.";
}

export function extractApiError(payload: unknown, status: number): string {
  if (typeof payload === "string" && payload.trim()) {
    return payload;
  }
  if (payload && typeof payload === "object") {
    const obj = payload as Record<string, unknown>;
    const detail = obj.detail ?? obj.message ?? obj.error;
    if (typeof detail === "string" && detail.trim()) {
      return detail;
    }
    if (Array.isArray(detail) && detail.length > 0) {
      return detail.map(formatValidationItem).join(" ");
    }
    if (detail && typeof detail === "object") {
      return formatValidationItem(detail);
    }
  }
  if (status === 401) return "Your session has expired. Please sign in again.";
  if (status === 409) return "This email is already registered.";
  if (status >= 500) return "The server encountered an issue. Please try again shortly.";
  return `Request failed (${status}).`;
}

async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, options);
  } catch {
    throw new ApiError("Unable to connect to the server. Please check that the backend is running.", 0);
  }
  if (!res.ok) {
    let message = extractApiError(null, res.status);
    try {
      const err = await res.json();
      message = extractApiError(err, res.status);
    } catch {
      // ignore non-JSON body
    }
    throw new ApiError(message, res.status);
  }
  return res.json();
}

export async function signup(payload: {
  email: string;
  name: string;
  password: string;
  diet: DietType;
  allergens: string[];
  city: string;
  delivery_address?: string;
  default_budget?: number;
}): Promise<{ access_token: string; user_id: string; email: string; name: string }> {
  return apiFetch("/api/auth/signup", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function login(payload: {
  email: string;
  password: string;
}): Promise<{ access_token: string; user_id: string; email: string; name: string }> {
  return apiFetch("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function createDemoToken(payload: {
  diet: DietType;
  allergens: string[];
  city: string;
  budget?: number;
}): Promise<{ token: string }> {
  return apiFetch("/api/eval/token", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function forgotPassword(email: string): Promise<{ message: string }> {
  return apiFetch("/api/auth/forgot-password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email }),
  });
}

export async function validateResetToken(
  token: string
): Promise<{ valid: boolean; message: string }> {
  return apiFetch("/api/auth/reset-password/validate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ token }),
  });
}

export async function resetPassword(payload: {
  token: string;
  new_password: string;
  confirm_password: string;
}): Promise<{ message: string }> {
  return apiFetch("/api/auth/reset-password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function getProfile(token: string): Promise<UserProfile> {
  return apiFetch("/api/profile", { headers: authHeaders(token) });
}

export async function updateProfile(
  token: string,
  payload: Partial<UserProfile>
): Promise<UserProfile> {
  return apiFetch("/api/profile", {
    method: "PUT",
    headers: authHeaders(token),
    body: JSON.stringify(payload),
  });
}

export async function searchRestaurants(
  token: string,
  params: Record<string, string | number | boolean | undefined>
): Promise<Restaurant[]> {
  const qs = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== "" && v !== null) {
      qs.set(k, String(v));
    }
  });
  return apiFetch(`/api/restaurants?${qs.toString()}`, {
    headers: authHeaders(token),
  });
}

export async function getRestaurantMenu(
  token: string,
  restaurantId: string,
  onlySafe = false
): Promise<RestaurantMenu> {
  return apiFetch(`/api/restaurants/${restaurantId}/menu?only_safe=${onlySafe}`, {
    headers: authHeaders(token),
  });
}

export async function getCart(token: string): Promise<Cart> {
  return apiFetch("/api/cart", { headers: authHeaders(token) });
}

export async function addToCart(
  token: string,
  dishId: string,
  quantity = 1
): Promise<Cart> {
  return apiFetch("/api/cart/items", {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ dish_id: dishId, quantity }),
  });
}

export async function updateCartItem(
  token: string,
  dishId: string,
  quantity: number
): Promise<Cart> {
  return apiFetch(`/api/cart/items/${dishId}`, {
    method: "PUT",
    headers: authHeaders(token),
    body: JSON.stringify({ quantity }),
  });
}

export async function removeCartItem(token: string, dishId: string): Promise<Cart> {
  return apiFetch(`/api/cart/items/${dishId}`, {
    method: "DELETE",
    headers: authHeaders(token),
  });
}

export async function previewOrder(token: string): Promise<OrderPreview> {
  return apiFetch("/api/orders/preview", {
    method: "POST",
    headers: authHeaders(token),
  });
}

export async function placeOrder(
  token: string,
  confirmationId: string,
  acknowledgeOver2000 = false
): Promise<Order> {
  return apiFetch("/api/orders/place", {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({
      confirmation_id: confirmationId,
      acknowledge_over_2000: acknowledgeOver2000,
    }),
  });
}

export async function listOrders(token: string): Promise<Order[]> {
  return apiFetch("/api/orders", { headers: authHeaders(token) });
}

export async function cancelOrder(
  token: string,
  orderId: string,
  reason?: string
): Promise<Order> {
  return apiFetch(`/api/orders/${orderId}/cancel`, {
    method: "POST",
    headers: authHeaders(token),
    body: JSON.stringify({ reason }),
  });
}

export async function listConversations(token: string): Promise<ConversationSummary[]> {
  return apiFetch("/api/conversations", { headers: authHeaders(token) });
}

export async function getConversationMessages(
  token: string,
  conversationId: string
): Promise<
  Array<{
    id: string;
    role: "user" | "assistant";
    content: string;
    tool_calls?: ToolCallTrace[];
    created_at?: string;
    presentation?: PresentationType;
    recommended_dishes?: RecommendedDish[];
    recommended_restaurants?: Restaurant[];
  }>
> {
  return apiFetch(`/api/conversations/${conversationId}/messages`, {
    headers: authHeaders(token),
  });
}

export async function streamChat(
  token: string,
  payload: {
    message: string;
    conversation_id?: string | null;
    acknowledge_over_2000?: boolean;
  },
  callbacks: {
    onMeta?: (meta: {
      conversation_id: string;
      provider: string;
      intent?: string;
      presentation?: PresentationType;
    }) => void;
    onToolCall?: (tc: ToolCallTrace) => void;
    onToken?: (text: string) => void;
    onDone?: (done: {
      conversation_id: string;
      reply: string;
      presentation?: PresentationType;
      tool_calls: ToolCallTrace[];
      recommended_dishes?: RecommendedDish[];
      recommended_restaurants?: Restaurant[];
      applied_filters?: AppliedFilters;
      provider?: string;
    }) => void;
  }
): Promise<void> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}/api/chat/stream`, {
      method: "POST",
      headers: authHeaders(token),
      body: JSON.stringify(payload),
    });
  } catch {
    throw new ApiError("Unable to connect to the server. Please try again.", 0);
  }
  if (!res.ok || !res.body) {
    let msg = extractApiError(null, res.status);
    try {
      const err = await res.json();
      msg = extractApiError(err, res.status);
    } catch {
      // ignore
    }
    throw new ApiError(msg, res.status);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let currentEvent = "message";
  let doneReceived = false;
  const seenToolKeys = new Set<string>();

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const lines = buffer.split("\n");
    buffer = lines.pop() || "";

    for (const rawLine of lines) {
      const line = rawLine.trimEnd();
      if (line.startsWith("event:")) {
        currentEvent = line.slice(6).trim();
      } else if (line.startsWith("data:")) {
        const jsonStr = line.slice(5).trim();
        if (!jsonStr) continue;
        const data = JSON.parse(jsonStr);
        if (currentEvent === "meta") callbacks.onMeta?.(data);
        else if (currentEvent === "tool_call") {
          const toolKey = `${data.tool}:${JSON.stringify(data.arguments || {})}`;
          if (!seenToolKeys.has(toolKey)) {
            seenToolKeys.add(toolKey);
            callbacks.onToolCall?.(data);
          }
        } else if (currentEvent === "token") {
          if (!doneReceived) callbacks.onToken?.(data.text);
        } else if (currentEvent === "done") {
          if (!doneReceived) {
            doneReceived = true;
            callbacks.onDone?.(data);
          }
        } else if (currentEvent === "error") {
          throw new ApiError(data.error || "Genie encountered an error while streaming.", 500);
        }
      }
    }
  }
}
