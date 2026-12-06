import { useEffect, useState } from "react";
import { api, setUnauthorizedHandler } from "./api.js";

const LOGIN_ERRORS = {
  google: "Google sign-in didn't work. Please try again.",
  unverified: "Your Google account's email isn't verified yet.",
};

export default function App() {
  // undefined = still checking, null = logged out, object = logged in
  const [user, setUser] = useState(undefined);
  const [deck, setDeck] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null));
    api.me().then(setUser).catch(() => setUser(null));
  }, []);

  async function logout() {
    await api.logout().catch(() => {});
    setDeck(null);
    setError("");
    setUser(null);
  }

  if (user === undefined) return <main><p className="muted">Loading...</p></main>;
  if (user === null) return <Login onLogin={setUser} />;

  return (
    <main>
      <header className="row">
        <h1 onClick={() => setDeck(null)}>Flashcards</h1>
        <span className="muted">{user.email}{user.role === "admin" && " (admin)"}</span>
        <button className="link" onClick={logout}>Log out</button>
      </header>
      {error && <p className="error">{error}</p>}
      {deck ? (
        <DeckView deck={deck} onBack={() => setDeck(null)} onError={setError} />
      ) : (
        <DeckList onOpen={setDeck} onError={setError} />
      )}
    </main>
  );
}

function DeckList({ onOpen, onError }) {
  const [decks, setDecks] = useState([]);
  const [name, setName] = useState("");

  const load = () => api.listDecks().then(setDecks).catch((e) => onError(e.message));
  useEffect(() => { load(); }, []);

  async function add(e) {
    e.preventDefault();
    if (!name.trim()) return;
    try {
      await api.createDeck(name);
      setName("");
      load();
    } catch (err) {
      onError(err.message);
    }
  }

  async function remove(id) {
    if (!confirm("Delete this deck and all its cards?")) return;
    await api.deleteDeck(id).catch((e) => onError(e.message));
    load();
  }

  return (
    <section>
      <form onSubmit={add} className="row">
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder="New deck name" />
        <button>Add deck</button>
      </form>
      {decks.length === 0 && <p className="muted">No decks yet. Create one above.</p>}
      <ul className="decks">
        {decks.map((d) => (
          <li key={d.id}>
            <button className="link" onClick={() => onOpen(d)}>{d.name}</button>
            <span className="muted">{d.card_count} cards</span>
            <button className="danger" onClick={() => remove(d.id)}>Delete</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function DeckView({ deck, onBack, onError }) {
  const [cards, setCards] = useState([]);
  const [front, setFront] = useState("");
  const [back, setBack] = useState("");
  const [studying, setStudying] = useState(false);

  const load = () => api.listCards(deck.id).then(setCards).catch((e) => onError(e.message));
  useEffect(() => { load(); }, [deck.id]);

  async function add(e) {
    e.preventDefault();
    if (!front.trim() || !back.trim()) return;
    try {
      await api.createCard(deck.id, front, back);
      setFront("");
      setBack("");
      load();
    } catch (err) {
      onError(err.message);
    }
  }

  async function remove(id) {
    await api.deleteCard(id).catch((e) => onError(e.message));
    load();
  }

  if (studying) return <Study cards={cards} onDone={() => setStudying(false)} />;

  return (
    <section>
      <div className="row">
        <button className="link" onClick={onBack}>&larr; All decks</button>
        <h2>{deck.name}</h2>
        <button disabled={cards.length === 0} onClick={() => setStudying(true)}>Study</button>
      </div>
      <form onSubmit={add} className="row">
        <input value={front} onChange={(e) => setFront(e.target.value)} placeholder="Front (question)" />
        <input value={back} onChange={(e) => setBack(e.target.value)} placeholder="Back (answer)" />
        <button>Add card</button>
      </form>
      <ul className="cards">
        {cards.map((c) => (
          <li key={c.id}>
            <strong>{c.front}</strong>
            <span>{c.back}</span>
            <button className="danger" onClick={() => remove(c.id)}>Delete</button>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Study({ cards, onDone }) {
  const [i, setI] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const card = cards[i];

  function next() {
    setFlipped(false);
    if (i + 1 < cards.length) setI(i + 1);
    else onDone();
  }

  return (
    <section className="study">
      <p className="muted">Card {i + 1} of {cards.length}. Click the card to flip it.</p>
      <div className={`flashcard ${flipped ? "flipped" : ""}`} onClick={() => setFlipped(!flipped)}>
        {flipped ? card.back : card.front}
      </div>
      <div className="row">
        <button className="link" onClick={onDone}>Stop</button>
        <button onClick={next}>{i + 1 < cards.length ? "Next" : "Finish"}</button>
      </div>
    </section>
  );
}

function Login({ onLogin }) {
  const [mode, setMode] = useState("login"); // or "signup"
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [googleEnabled, setGoogleEnabled] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(() => {
    // After a failed Google sign-in the server sends us to /?login_error=...
    const code = new URLSearchParams(window.location.search).get("login_error");
    return code ? LOGIN_ERRORS[code] || LOGIN_ERRORS.google : "";
  });

  useEffect(() => {
    if (window.location.search) window.history.replaceState(null, "", "/");
    api.authConfig().then((c) => setGoogleEnabled(c.google_enabled)).catch(() => {});
  }, []);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const user = mode === "login" ? await api.login(email, password) : await api.signup(email, password);
      onLogin(user);
    } catch (err) {
      setError(err.status === 422 ? "Please enter a valid email and a password of at least 8 characters." : err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login">
      <h1>Flashcards</h1>
      <h2>{mode === "login" ? "Log in" : "Create an account"}</h2>
      {error && <p className="error">{error}</p>}
      <form onSubmit={submit}>
        <input type="email" autoComplete="email" placeholder="Email" required
          value={email} onChange={(e) => setEmail(e.target.value)} />
        <input type="password" placeholder="Password (at least 8 characters)" required minLength={mode === "signup" ? 8 : 1}
          autoComplete={mode === "login" ? "current-password" : "new-password"}
          value={password} onChange={(e) => setPassword(e.target.value)} />
        <button disabled={busy}>{mode === "login" ? "Log in" : "Sign up"}</button>
      </form>
      {googleEnabled && (
        <>
          <p className="muted or">or</p>
          {/* A normal link, not fetch: the browser has to actually visit Google. */}
          <a className="google" href="/api/auth/google/login">Continue with Google</a>
        </>
      )}
      <p className="muted">
        {mode === "login" ? "No account yet? " : "Already have an account? "}
        <button className="link" onClick={() => { setMode(mode === "login" ? "signup" : "login"); setError(""); }}>
          {mode === "login" ? "Sign up" : "Log in"}
        </button>
      </p>
    </main>
  );
}
