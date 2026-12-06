// Small wrapper around fetch for the /api endpoints.
// The login cookie is sent automatically because the API is on the same site.

// App.jsx sets this so any "401 Not logged in" sends you back to the login screen
// (for example when your session expired in another tab).
let onUnauthorized = () => {};
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

async function request(method, path, body) {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && !path.startsWith("/auth/")) onUnauthorized();
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    // FastAPI puts a message in "detail"; validation errors are a list.
    const detail = typeof data.detail === "string" ? data.detail : `${method} ${path} failed: ${res.status}`;
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }
  return res.status === 204 ? null : res.json();
}

export const api = {
  // Auth
  authConfig: () => request("GET", "/auth/config"),
  me: () => request("GET", "/auth/me"),
  signup: (email, password) => request("POST", "/auth/signup", { email, password }),
  login: (email, password) => request("POST", "/auth/login", { email, password }),
  logout: () => request("POST", "/auth/logout"),

  // Decks and cards
  listDecks: () => request("GET", "/decks"),
  createDeck: (name) => request("POST", "/decks", { name }),
  deleteDeck: (id) => request("DELETE", `/decks/${id}`),
  listCards: (deckId) => request("GET", `/decks/${deckId}/cards`),
  createCard: (deckId, front, back) => request("POST", `/decks/${deckId}/cards`, { front, back }),
  deleteCard: (id) => request("DELETE", `/cards/${id}`),
};
