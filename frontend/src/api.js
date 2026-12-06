// Small wrapper around fetch for the /api endpoints.
// The login cookie is sent automatically because the API is on the same site.

// App.jsx sets this so any "401 Not logged in" sends you back to the login screen
// (for example when your session expired in another tab).
let onUnauthorized = () => {};
export function setUnauthorizedHandler(fn) {
  onUnauthorized = fn;
}

// Your time zone, e.g. "Europe/Berlin". The server uses it to know when your
// day starts, for "due today" and the new-cards-per-day limit.
const TIMEZONE = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

async function request(method, path, body) {
  const headers = { "X-Timezone": TIMEZONE };
  if (body) headers["Content-Type"] = "application/json";
  const res = await fetch(`/api${path}`, {
    method,
    headers,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (res.status === 401 && !path.startsWith("/auth/")) onUnauthorized();
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    // FastAPI puts a message in "detail"; validation errors are a list.
    const detail = typeof data.detail === "string" ? data.detail : `${method} ${path} failed: ${res.status}`;
    const err = new Error(detail);
    err.status = res.status;
    // The CSV import answers with a list of plain-text problems ("Line 3: ...").
    if (Array.isArray(data.detail) && data.detail.every((d) => typeof d === "string")) {
      err.message = "The file wasn't imported.";
      err.problems = data.detail;
    }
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

  // Levels, chapters, personal decks and cards
  listLevels: () => request("GET", "/levels"),
  myDecks: () => request("GET", "/decks"),
  createDeck: (name) => request("POST", "/decks", { name }),
  deleteDeck: (id) => request("DELETE", `/decks/${id}`),
  getDeck: (id) => request("GET", `/decks/${id}`),
  renameDeck: (id, name) => request("PUT", `/decks/${id}`, { name }),
  listCards: (deckId) => request("GET", `/decks/${deckId}/cards`),
  createCard: (deckId, card) => request("POST", `/decks/${deckId}/cards`, card),
  updateCard: (id, card) => request("PUT", `/cards/${id}`, card),
  deleteCard: (id) => request("DELETE", `/cards/${id}`),
  importCsv: (deckId, csv, replace) => request("POST", `/decks/${deckId}/import`, { csv, replace }),

  // Spaced repetition
  study: (deckId) => request("GET", `/decks/${deckId}/study`),
  review: (cardId, rating, durationMs) => request("POST", `/cards/${cardId}/review`, { rating, duration_ms: durationMs }),
};
