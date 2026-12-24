export type DietType = "veg" | "nonveg" | "jain" | "eggetarian";

export interface UserProfile {
  user_id: string;
  email: string;
  name: string;
  diet: DietType;
  allergens: string[];
  city: string;
  delivery_address: string;
  lat: number;
  lng: number;
  default_budget: number | null;
  max_spice_level: number;
  preferred_cuisines: string[];
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  distance_km?: number;
  estimated_eta_minutes?: number;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  allergen_info_complete?: boolean;
  price: number;
  prep_minutes: number;
  rating: number;
  safety_ok: boolean;
  safety_reason?: string | null;
}

export interface RestaurantMenu {
  restaurant: Restaurant;
  dishes: Dish[];
}

export interface CartItem {
  dish_id: string;
  dish_name: string;
  restaurant_id: string;
  restaurant_name: string;
  veg_type: string;
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface Cart {
  cart_id: string;
  user_id: string;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total: number;
  estimated_eta_minutes?: number | null;
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  user_id: string;
  items: CartItem[];
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total: number;
  eta_minutes: number;
  delivery_address: string;
  requires_over_2000_ack: boolean;
  budget_limit?: number | null;
  within_budget: boolean;
  warnings: string[];
}

export interface OrderItem {
  dish_id: string;
  dish_name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
}

export interface OrderStatusEvent {
  status: string;
  note: string;
  created_at: string;
}

export interface Order {
  order_id: string;
  user_id: string;
  restaurant_id: string;
  restaurant_name?: string | null;
  status: string;
  subtotal: number;
  delivery_fee: number;
  tax: number;
  total: number;
  eta_minutes: number;
  delivery_address: string;
  items: OrderItem[];
  status_history: OrderStatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface ToolCallTrace {
  tool: string;
  arguments: Record<string, unknown>;
  is_error: boolean;
  result: unknown;
}

export interface RecommendedDish {
  id: string;
  restaurant_id: string;
  restaurant_name: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  spice_level: number;
  allergens: string[];
  allergen_info_complete?: boolean;
  price: number;
  prep_minutes: number;
  rating: number;
  estimated_eta_minutes?: number | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  tool_calls?: ToolCallTrace[];
  recommended_dishes?: RecommendedDish[];
  provider?: string;
}
