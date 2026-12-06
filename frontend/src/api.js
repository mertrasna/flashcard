// Small wrapper around fetch for the /api endpoints.
async function request(method, path, body) {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) throw new Error(`${method} ${path} failed: ${res.status}`);
  return res.status === 204 ? null : res.json();
}

export const api = {
  listDecks: () => request("GET", "/decks"),
  createDeck: (name) => request("POST", "/decks", { name }),
  deleteDeck: (id) => request("DELETE", `/decks/${id}`),
  listCards: (deckId) => request("GET", `/decks/${deckId}/cards`),
  createCard: (deckId, front, back) => request("POST", `/decks/${deckId}/cards`, { front, back }),
  deleteCard: (id) => request("DELETE", `/cards/${id}`),
};
