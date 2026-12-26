export type Diet = 'veg' | 'jain' | 'eggetarian' | 'nonveg'
export type VegType = 'veg' | 'egg' | 'nonveg'
export type OrderStatus = 'pending' | 'placed' | 'accepted' | 'confirmed' | 'preparing' | 'out_for_delivery' | 'delivered' | 'cancelled'

export interface User {
  id: string; email: string; diet: Diet; allergens: string[]; default_budget: number | null; address: string | null; city: string
}
export interface AuthResponse { token: string; token_type: string; user?: User }
export interface Restaurant { id: string; name: string; city: string; cuisine: string; description: string; lat: number; lng: number; rating: number; open_hours: string; is_open: boolean; price_band: number; base_prep_minutes?: number; menu_count?: number }
export interface Dish { id: string; restaurant_id: string; name: string; veg_type: VegType; jain_friendly: boolean; spice_level: number; allergens: string[]; price: number | string; prep_minutes: number; rating: number | string; is_available: boolean; description: string | null }
export interface MenuResponse { restaurant_id: string; dishes: Dish[] }
export interface CartItem { id: string; dish_id: string; quantity: number; unit_price: number | string; subtotal: number | string; dish_name: string | null }
export interface Cart { id: string; user_id: string; restaurant_id: string | null; items: CartItem[]; subtotal: number | string; total: number | string }
export interface OrderItem { dish_id: string; name: string; quantity: number; unit_price: number | string; subtotal: number | string }
export interface Order { id: string; user_id: string; restaurant_id: string; order_items: OrderItem[]; total_amount: number | string; delivery_eta: string | null; delivery_eta_minutes: number | null; estimated_delivery_at: string | null; status: OrderStatus; created_at: string; updated_at: string }
export interface OrderTracking { order_id: string; status: OrderStatus; delivery_eta: string | null; delivery_eta_minutes: number | null; estimated_delivery_at: string | null }
export interface OrderPreview { restaurant_id: string; items: OrderItem[]; subtotal: number | string; total_amount: number | string; delivery_eta_minutes: number; requires_additional_confirmation: boolean; confirmation_id: string; expires_at: string }
export interface ToolCall { tool_call_id: string; name: string; args: Record<string, unknown>; success: boolean; result: unknown }
export interface ChatResponse { conversation_id: string; response: string | null; tool_calls: ToolCall[]; needs_clarification: boolean; awaiting_confirmation: boolean; confirmation: Record<string, unknown> | null; interrupted: boolean }
export interface Conversation { id: string; title: string; thread_id: string; created_at: string; updated_at: string }
export interface ConversationMessage { id: string; conversation_id: string; role: 'user' | 'assistant' | 'tool'; content: string; tool_calls: ToolCall[] | null; metadata: Record<string, unknown> | null; request_id: string | null; created_at: string }
