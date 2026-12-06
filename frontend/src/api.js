const USER_API = import.meta.env.VITE_USER_API || 'http://localhost:8001';
const CATALOG_API = import.meta.env.VITE_CATALOG_API || 'http://localhost:8002';
const ORDER_API = import.meta.env.VITE_ORDER_API || 'http://localhost:8003';

async function request(url, options = {}) {
  const res = await fetch(url, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...(options.headers || {}),
    },
  });

  if (res.status === 204) return null;

  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = Array.isArray(data?.detail)
      ? data.detail.map((e) => e.msg).join(', ')
      : data?.detail || `Ошибка сервера (${res.status})`;
    throw new Error(detail);
  }
  return data;
}

// --- Ф-01, Ф-02: User Service ---
export const userApi = {
  login: (email, password) =>
    request(`${USER_API}/login`, {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  register: (payload) =>
    request(`${USER_API}/registration`, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
};

// --- Ф-03, Ф-04, Ф-05: Catalog Service ---
export const catalogApi = {
  getCategories: () => request(`${CATALOG_API}/categories`),
  getAllGifts: async () => {
    const gifts = [];
    const limit = 100;
    for (let skip = 0; ; skip += limit) {
      const page = await request(`${CATALOG_API}/gifts?skip=${skip}&limit=${limit}`);
      gifts.push(...page);
      if (page.length < limit) return gifts;
    }
  },
  getGiftById: (giftId) => request(`${CATALOG_API}/gifts/${giftId}`),
  getGiftsByProfile: (gender, age) =>
    request(`${CATALOG_API}/gifts/by-profile?gender=${gender}&age=${age}`),
  getGiftsByCategories: (categoryIds) => {
    if (!categoryIds || categoryIds.length === 0) return Promise.resolve([]);
    const params = categoryIds.map((id) => `category_ids=${id}`).join('&');
    return request(`${CATALOG_API}/gifts/by-categories?${params}`);
  },
};

// --- Ф-06, Ф-07, Ф-08, Ф-09, Ф-10: Order Service ---
export const orderApi = {
  // Избранное
  getFavorites: (userId) =>
    request(`${ORDER_API}/favorites`, { headers: { 'X-User-Id': String(userId) } }),
  addFavorite: (userId, giftId) =>
    request(`${ORDER_API}/favorites`, {
      method: 'POST',
      headers: { 'X-User-Id': String(userId) },
      body: JSON.stringify({ gift_id: giftId }),
    }),
  removeFavorite: (userId, giftId) =>
    request(`${ORDER_API}/favorites/${giftId}`, {
      method: 'DELETE',
      headers: { 'X-User-Id': String(userId) },
    }),

  // Корзина
  getCart: (userId) =>
    request(`${ORDER_API}/cart`, { headers: { 'X-User-Id': String(userId) } }),
  addToCart: (userId, giftId, itemCount = 1) =>
    request(`${ORDER_API}/cart`, {
      method: 'POST',
      headers: { 'X-User-Id': String(userId) },
      body: JSON.stringify({ gift_id: giftId, item_count: itemCount }),
    }),
  updateCartItem: (userId, cartId, itemCount) =>
    request(`${ORDER_API}/cart/${cartId}`, {
      method: 'PUT',
      headers: { 'X-User-Id': String(userId) },
      body: JSON.stringify({ item_count: itemCount }),
    }),
  deleteCartItem: (userId, cartId) =>
    request(`${ORDER_API}/cart/${cartId}`, {
      method: 'DELETE',
      headers: { 'X-User-Id': String(userId) },
    }),

  // Заказы
  getOrders: (userId) =>
    request(`${ORDER_API}/orders`, { headers: { 'X-User-Id': String(userId) } }),
  getOrderDetail: (userId, orderId) =>
    request(`${ORDER_API}/orders/${orderId}`, { headers: { 'X-User-Id': String(userId) } }),
  createOrder: (userId, orderData) =>
    request(`${ORDER_API}/orders`, {
      method: 'POST',
      headers: { 'X-User-Id': String(userId) },
      body: JSON.stringify(orderData),
    }),

  // Уведомления
  getNotifications: (userId) =>
    request(`${ORDER_API}/notifications`, { headers: { 'X-User-Id': String(userId) } }),
};
