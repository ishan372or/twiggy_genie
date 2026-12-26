import { api, agentApi } from './client'
import type { Cart, Dish, MenuResponse, Order, OrderPreview, OrderTracking, Restaurant, User, ChatResponse, Conversation, ConversationMessage } from '../types'
export { authApi } from './client'

const query = (params: Record<string, string | number | boolean | null | undefined>) => {
  const search = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => { if (value !== null && value !== undefined && value !== '') search.set(key, String(value)) })
  const result = search.toString(); return result ? `?${result}` : ''
}

export const restaurantApi = {
  list: (filters: Record<string, string | number | boolean | null | undefined>) => api.get<Restaurant[]>(`/api/restaurants${query(filters)}`),
  detail: (id: string) => api.get<Restaurant>(`/api/restaurants/${id}`),
  menu: (id: string) => api.get<MenuResponse>(`/api/restaurants/${id}/menu?available_only=true`),
  dish: (id: string) => api.get<Dish>(`/api/dishes/${id}`),
}
export const cartApi = {
  get: () => api.get<Cart>('/api/cart'),
  add: (dish_id: string, quantity = 1) => api.post<Cart>('/api/cart/items', { dish_id, quantity }),
  update: (id: string, quantity: number) => api.put<Cart>(`/api/cart/items/${id}`, { quantity }),
  remove: (id: string) => api.delete<Cart>(`/api/cart/items/${id}`),
}
export const orderApi = {
  list: () => api.get<Order[]>('/api/orders'),
  detail: (id: string) => api.get<Order>(`/api/orders/${id}`),
  preview: () => api.post<OrderPreview>('/api/orders/preview'),
  cancel: (id: string) => api.post<OrderTracking>(`/api/orders/${id}/cancel`),
}
export const profileApi = {
  get: () => api.get<User>('/api/users/me'),
  update: (body: Partial<Pick<User, 'diet' | 'allergens' | 'default_budget' | 'address' | 'city'>>) => api.put<User>('/api/users/me', body),
}
export const chatApi = {
  send: (body: { message?: string; conversation_id?: string; confirmation_response?: string | boolean; request_id?: string }) => agentApi.post<ChatResponse>('/chat', body),
}
export const conversationApi = {
  list: () => api.get<Conversation[]>('/api/conversations'),
  create: (title = 'New conversation') => api.post<Conversation>('/api/conversations', { title }),
  messages: (id: string) => api.get<ConversationMessage[]>(`/api/conversations/${id}/messages`),
  remove: (id: string) => api.delete<void>(`/api/conversations/${id}`),
}
