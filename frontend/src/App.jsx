import { useEffect, useState } from "react";
import { api } from "./api.js";

export default function App() {
  const [deck, setDeck] = useState(null);
  const [error, setError] = useState("");

  return (
    <main>
      <header>
        <h1 onClick={() => setDeck(null)}>Flashcards</h1>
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
