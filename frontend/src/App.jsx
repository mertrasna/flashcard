import { useEffect, useMemo, useRef, useState } from "react";
import { api, setUnauthorizedHandler } from "./api.js";

const LOGIN_ERRORS = {
  google: "Google sign-in didn't work. Please try again.",
  unverified: "Your Google account's email isn't verified yet.",
};

// Where you are is kept in the address bar, so refresh keeps your place, Back
// works, and you can send a classmate a link:
//   /#/A1/3   level A1, chapter 3
//   /#/my/12  your personal deck 12
function readHash() {
  const [, a, b] = window.location.hash.split("/");
  if (a === "my") return { mine: b ? Number(b) : null };
  return { level: a || null, chapter: b ? Number(b) : null };
}
function go(path) {
  window.location.hash = path ? `/${path}` : "";
}

export default function App() {
  // undefined = still checking, null = logged out, object = logged in
  const [user, setUser] = useState(undefined);
  const [place, setPlace] = useState(readHash);
  const [levels, setLevels] = useState(null);
  const [myDecks, setMyDecks] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null));
    api.me().then(setUser).catch(() => setUser(null));
    const onHash = () => { setPlace(readHash()); setError(""); };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  // Reloaded after every change, so the word and "due" counts stay right.
  const loadAll = () => Promise.all([api.listLevels(), api.myDecks()])
    .then(([l, d]) => { setLevels(l); setMyDecks(d); })
    .catch((e) => setError(e.message));
  useEffect(() => { if (user) loadAll(); }, [user]);

  async function logout() {
    await api.logout().catch(() => {});
    setError("");
    setLevels(null);
    setMyDecks(null);
    setUser(null);
  }

  if (user === undefined) return <main><p className="muted">Loading...</p></main>;
  if (user === null) return <Login onLogin={setUser} />;

  const level = levels?.find((l) => l.code === place.level);
  const chapter = level?.chapters.find((c) => c.chapter === place.chapter);
  const mine = myDecks?.find((d) => d.id === place.mine);

  let content, crumbs = null;
  if (!levels || !myDecks) content = <p className="muted">Loading...</p>;
  else if (chapter) {
    content = <DeckView key={chapter.deck_id} deckId={chapter.deck_id} prefix={level.code} onChanged={loadAll} onError={setError} />;
    crumbs = <><button className="link" onClick={() => go(level.code)}>{level.code}</button><span>/</span><span>Kapitel {chapter.chapter}</span></>;
  } else if (level) {
    content = <ChapterList level={level} />;
    crumbs = <span>{level.code}</span>;
  } else if (mine) {
    content = <DeckView key={mine.id} deckId={mine.id} onChanged={loadAll} onError={setError} onDeleted={() => { go(null); loadAll(); }} />;
    crumbs = <span>{mine.name}</span>;
  } else content = <Home levels={levels} myDecks={myDecks} onChanged={loadAll} onError={setError} />;

  return (
    <main>
      <header className="row">
        <h1 onClick={() => go(null)}>Vokabelbuch</h1>
        <span className="muted email">{user.email}{user.role === "admin" && " (admin)"}</span>
        <button className="link" onClick={logout}>Log out</button>
      </header>
      {crumbs && (
        <nav className="crumbs">
          <button className="link" onClick={() => go(null)}>Home</button>
          <span>/</span>
          {crumbs}
        </nav>
      )}
      {error && <p className="error">{error}</p>}
      {content}
    </main>
  );
}

// "3 due · 5 new", or "All done" when there's nothing to study today.
function DueBadge({ due, new: fresh, total }) {
  if (!total) return null;
  if (!due && !fresh) return <span className="badge done">All done today</span>;
  return (
    <span className="badge">
      {due > 0 && <span className="due">{due} due</span>}
      {due > 0 && fresh > 0 && " · "}
      {fresh > 0 && <span className="new">{fresh} new</span>}
    </span>
  );
}

// How many of the words you've learned (past the first learning steps).
function Progress({ learned, total }) {
  if (!total) return null;
  const pct = Math.round((100 * learned) / total);
  return (
    <span className="progress" title={`${learned} of ${total} words learned`}>
      <span className="bar"><span style={{ width: `${pct}%` }} /></span>
      <span className="label">{learned}/{total} learned</span>
    </span>
  );
}

const sum = (list, key) => list.reduce((n, x) => n + x[key], 0);

function Home({ levels, myDecks, onChanged, onError }) {
  async function newDeck() {
    const name = prompt("Name of your new deck", "My words");
    if (!name || !name.trim()) return;
    try {
      const deck = await api.createDeck(name);
      await onChanged();
      go(`my/${deck.id}`);
    } catch (e) {
      onError(e.message);
    }
  }

  return (
    <>
      <section>
        <h2 className="title">Choose your level</h2>
        <div className="tiles">
          {levels.map((l) => {
            const words = sum(l.chapters, "card_count");
            return (
              <button key={l.code} className="tile" onClick={() => go(l.code)}>
                <strong>{l.code}</strong>
                <span>{words} words</span>
                <DueBadge due={sum(l.chapters, "due")} new={sum(l.chapters, "new")} total={words} />
              </button>
            );
          })}
        </div>
      </section>

      <section className="my-decks">
        <div className="row">
          <h2>My decks</h2>
          <button className="secondary" onClick={newDeck}>+ New deck</button>
        </div>
        {myDecks.length === 0 ? (
          <p className="muted">Your own words, private to you. Make a deck for words from a film, a song or work.</p>
        ) : (
          <div className="tiles">
            {myDecks.map((d) => (
              <button key={d.id} className="tile chapter" onClick={() => go(`my/${d.id}`)}>
                <span className="name">{d.name}</span>
                <span>{d.card_count} words</span>
                <DueBadge due={d.due} new={d.new} total={d.card_count} />
                <Progress learned={d.learned} total={d.card_count} />
              </button>
            ))}
          </div>
        )}
      </section>
    </>
  );
}

function ChapterList({ level }) {
  return (
    <section>
      <h2 className="title">{level.code}: choose a chapter</h2>
      <div className="tiles">
        {level.chapters.map((c) => (
          <button key={c.deck_id} className="tile chapter" onClick={() => go(`${level.code}/${c.chapter}`)}>
            <strong>{c.chapter}</strong>
            <span className="name">{c.name}</span>
            <span>{c.card_count} words</span>
            <DueBadge due={c.due} new={c.new} total={c.card_count} />
            <Progress learned={c.learned} total={c.card_count} />
          </button>
        ))}
      </div>
    </section>
  );
}

// ---------- One deck (chapter or personal): study, browse, and edit ----------

const EMPTY = { front: "", back: "", gender: "", plural: "", praeteritum: "", partizip2: "", example: "" };

function DeckView({ deckId, prefix, onChanged, onError, onDeleted }) {
  const [deck, setDeck] = useState(null);
  const [cards, setCards] = useState([]);
  const [mode, setMode] = useState(null); // null, "study" (spaced repetition) or "browse"
  const [editing, setEditing] = useState(null); // card id, "new", or null
  const [importing, setImporting] = useState(false);
  const [filter, setFilter] = useState("");

  const personal = deck?.kind === "personal";
  const load = () => Promise.all([api.getDeck(deckId), api.listCards(deckId)])
    .then(([d, c]) => { setDeck(d); setCards(c); })
    .catch((e) => onError(e.message));
  useEffect(() => { load(); }, []);
  const reload = () => { load(); onChanged(); };

  async function save(card) {
    try {
      if (editing === "new") await api.createCard(deckId, card);
      else await api.updateCard(editing, card);
      setEditing(editing === "new" ? "new" : null); // keep the form open to add the next word
      reload();
      return true;
    } catch (err) {
      onError(err.message);
      return false;
    }
  }

  async function remove(card) {
    if (!confirm(`Delete "${card.front}"?`)) return;
    await api.deleteCard(card.id).catch((e) => onError(e.message));
    reload();
  }

  async function rename() {
    const name = prompt(personal ? "Deck name" : "Chapter title", deck.name);
    if (!name || !name.trim()) return;
    await api.renameDeck(deck.id, name).catch((e) => onError(e.message));
    reload();
  }

  async function removeDeck() {
    if (!confirm(`Delete the deck "${deck.name}" and all ${cards.length} words in it? This can't be undone.`)) return;
    try {
      await api.deleteDeck(deck.id);
      onDeleted();
    } catch (e) {
      onError(e.message);
    }
  }

  if (!deck) return <p className="muted">Loading...</p>;
  const done = () => { setMode(null); reload(); };
  if (mode === "study") return <Study deckId={deckId} onDone={done} onError={onError} />;
  if (mode === "browse") return <Browse cards={cards} onDone={done} />;

  const q = filter.trim().toLowerCase();
  const shown = q ? cards.filter((c) => `${c.front} ${c.back}`.toLowerCase().includes(q)) : cards;
  const toStudy = deck.due + deck.new;

  return (
    <section>
      <div className="row wrap">
        <h2>{prefix && `${prefix} · `}{deck.name}</h2>
        {deck.can_edit && <button className="link" onClick={rename}>Rename</button>}
        {personal && <button className="danger" onClick={removeDeck}>Delete deck</button>}
      </div>

      {cards.length > 0 && (
        <div className="row wrap study-bar">
          <button disabled={toStudy === 0} onClick={() => setMode("study")}>
            {toStudy === 0 ? "All done for today" : "Study now"}
          </button>
          <DueBadge due={deck.due} new={deck.new} total={cards.length} />
          <Progress learned={deck.learned} total={cards.length} />
          <button className="link" onClick={() => setMode("browse")}>Browse all {cards.length}</button>
        </div>
      )}

      {deck.can_edit && (
        <div className={`row wrap ${personal ? "edit-bar" : "admin-bar"}`}>
          <button className="secondary" onClick={() => { setEditing("new"); setImporting(false); }}>+ Add word</button>
          <button className="secondary" onClick={() => { setImporting(!importing); setEditing(null); }}>Import CSV</button>
        </div>
      )}
      {importing && <CsvImport deckId={deck.id} hasCards={cards.length > 0} onDone={() => { setImporting(false); reload(); }} />}
      {editing === "new" && <CardForm initial={EMPTY} onSave={save} onCancel={() => setEditing(null)} submitLabel="Add word" />}

      {cards.length === 0 && (
        <p className="muted">No words in this {personal ? "deck" : "chapter"} yet.{deck.can_edit && " Add some above or import a CSV file."}</p>
      )}
      {cards.length > 8 && (
        <input className="filter" placeholder={`Search this ${personal ? "deck" : "chapter"}`} value={filter} onChange={(e) => setFilter(e.target.value)} />
      )}
      <ul className="cards">
        {shown.map((c) => editing === c.id ? (
          <li key={c.id}><CardForm initial={c} onSave={save} onCancel={() => setEditing(null)} submitLabel="Save" /></li>
        ) : (
          <li key={c.id}>
            <div className="word">
              <Word card={c} />
              <span>{c.back}</span>
              {c.example && <em className="muted">{c.example}</em>}
            </div>
            {deck.can_edit && (
              <div className="actions">
                <button className="link" onClick={() => setEditing(c.id)}>Edit</button>
                <button className="danger" onClick={() => remove(c)}>Delete</button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

// "das Haus (Pl. Häuser)" or "laufen · lief · ist gelaufen", with the article
// coloured by gender (der blue, die red, das green), a common way to learn them.
function Word({ card, big = false }) {
  const forms = [card.praeteritum, card.partizip2].filter(Boolean);
  return (
    <strong className={big ? "big" : ""}>
      {card.gender && <span className={`g-${card.gender}`}>{card.gender} </span>}
      {card.front}
      {card.plural && <span className="forms"> (Pl. {card.plural})</span>}
      {forms.length > 0 && <span className="forms"> · {forms.join(" · ")}</span>}
    </strong>
  );
}

function CardForm({ initial, onSave, onCancel, submitLabel }) {
  const [card, setCard] = useState(() => {
    const c = { ...EMPTY };
    for (const k of Object.keys(EMPTY)) c[k] = initial[k] ?? "";
    return c;
  });
  const set = (k) => (e) => setCard({ ...card, [k]: e.target.value });

  async function submit(e) {
    e.preventDefault();
    if (!card.front.trim() || !card.back.trim()) return;
    if (await onSave(card) && submitLabel === "Add word") setCard({ ...EMPTY });
  }

  return (
    <form className="card-form" onSubmit={submit}>
      <div className="row">
        <select value={card.gender} onChange={set("gender")} aria-label="Gender">
          <option value="">(no article)</option>
          <option value="der">der</option>
          <option value="die">die</option>
          <option value="das">das</option>
        </select>
        <input autoFocus placeholder="German *" value={card.front} onChange={set("front")} />
        <input placeholder="English *" value={card.back} onChange={set("back")} />
      </div>
      <div className="row">
        <input placeholder="Plural (nouns)" value={card.plural} onChange={set("plural")} />
        <input placeholder="Präteritum (verbs)" value={card.praeteritum} onChange={set("praeteritum")} />
        <input placeholder="Partizip II (verbs)" value={card.partizip2} onChange={set("partizip2")} />
      </div>
      <div className="row">
        <input placeholder="Example sentence" value={card.example} onChange={set("example")} />
        <button type="button" className="link" onClick={onCancel}>Cancel</button>
        <button>{submitLabel}</button>
      </div>
    </form>
  );
}

function CsvImport({ deckId, hasCards, onDone }) {
  const [file, setFile] = useState(null);
  const [replace, setReplace] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problems, setProblems] = useState([]);
  const [result, setResult] = useState("");

  async function submit(e) {
    e.preventDefault();
    if (!file) return;
    setBusy(true);
    setProblems([]);
    setResult("");
    try {
      const r = await api.importCsv(deckId, await file.text(), replace);
      setResult(`Imported ${r.imported} words${r.replaced ? `, replacing ${r.replaced}` : ""}.`);
      onDone();
    } catch (err) {
      setProblems(err.problems || [err.message]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="import" onSubmit={submit}>
      <p className="muted">
        A .csv file with a header line. Required columns: <code>german</code>, <code>english</code>.
        Optional: <code>gender</code> (der/die/das), <code>plural</code>, <code>praeteritum</code>,{" "}
        <code>partizip2</code>, <code>example</code>.{" "}
        <a href={TEMPLATE} download="words-template.csv">Download a template</a>
      </p>
      <div className="row">
        <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files[0] || null)} />
        {hasCards && (
          <label className="check">
            <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} />
            Replace the current words
          </label>
        )}
        <button disabled={!file || busy}>{busy ? "Importing..." : "Import"}</button>
      </div>
      {result && <p className="ok">{result}</p>}
      {problems.length > 0 && (
        <ul className="problems">{problems.map((p, i) => <li key={i}>{p}</li>)}</ul>
      )}
    </form>
  );
}

const TEMPLATE = "data:text/csv;charset=utf-8," + encodeURIComponent(
  "german,english,gender,plural,praeteritum,partizip2,example\n" +
  "Haus,house,das,Häuser,,,Das Haus ist groß.\n" +
  "laufen,to run,,,lief,ist gelaufen,Ich laufe jeden Tag.\n",
);

// ---------- Study: spaced repetition (FSRS) ----------
//
// The server gives today's cards: ones due for review first, then new ones.
// You see one side, press Show answer, then say how well you knew it. The
// server picks the next date. Cards still in their first learning steps
// (1 minute, 10 minutes) come back later in this same session.

const RATINGS = [
  { value: 1, label: "Again", key: "1", cls: "again" },
  { value: 2, label: "Hard", key: "2", cls: "hard" },
  { value: 3, label: "Good", key: "3", cls: "good" },
  { value: 4, label: "Easy", key: "4", cls: "easy" },
];

// Learning cards that are due come first; then the main queue; and if only
// learning cards are left, show the soonest one early (like Anki does).
function pickNext(learning, queue) {
  const now = Date.now();
  if (learning.length && new Date(learning[0].due) <= now) return ["learning", 0];
  if (queue.length) return ["queue", 0];
  if (learning.length) return ["learning", 0];
  return null;
}

function Study({ deckId, onDone, onError }) {
  const [direction, setDirection] = useState(() => localStorage.getItem("direction") || "de-en");
  const [queue, setQueue] = useState(null); // review + new cards, in order
  const [learning, setLearning] = useState([]); // coming back in this session, sorted by due
  const [current, setCurrent] = useState(null);
  const [revealed, setRevealed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [reviewed, setReviewed] = useState(0);
  const shownAt = useRef(Date.now());

  useEffect(() => {
    api.study(deckId).then((r) => {
      setQueue(r.items.filter((i) => i.kind !== "learning"));
      setLearning(r.items.filter((i) => i.kind === "learning"));
    }).catch((e) => { onError(e.message); onDone(); });
  }, []);

  // Pick the next card whenever there's no current one.
  useEffect(() => {
    if (queue === null || current) return;
    const next = pickNext(learning, queue);
    if (!next) return;
    const [list, i] = next;
    if (list === "queue") { setCurrent(queue[i]); setQueue(queue.slice(1)); }
    else { setCurrent(learning[i]); setLearning(learning.slice(1)); }
    setRevealed(false);
    shownAt.current = Date.now();
  }, [queue, learning, current]);

  async function answer(rating) {
    if (busy || !current) return;
    setBusy(true);
    try {
      const r = await api.review(current.card.id, rating, Date.now() - shownAt.current);
      if (r.again) setLearning((l) => [...l, r.again].sort((a, b) => new Date(a.due) - new Date(b.due)));
      setReviewed((n) => n + 1);
      setCurrent(null);
    } catch (e) {
      onError(e.message);
    } finally {
      setBusy(false);
    }
  }

  // Keyboard: space or Enter shows the answer, then 1-4 rate it.
  useEffect(() => {
    function onKey(e) {
      if (e.target.tagName === "SELECT" || e.target.tagName === "INPUT") return;
      if (!revealed && (e.key === " " || e.key === "Enter")) { e.preventDefault(); setRevealed(true); }
      else if (revealed) {
        const r = RATINGS.find((x) => x.key === e.key);
        if (r) answer(r.value);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  if (queue === null) return <p className="muted">Loading...</p>;

  if (!current) {
    return (
      <section className="study">
        <div className="flashcard finished">
          <span className="big">Fertig! 🎉</span>
          <span className="muted">
            {reviewed > 0 ? `You studied ${reviewed} card${reviewed === 1 ? "" : "s"}. ` : ""}
            Nothing else is due in this deck today.
          </span>
        </div>
        <button onClick={onDone}>Back to the deck</button>
      </section>
    );
  }

  const counts = {
    new: queue.filter((i) => i.kind === "new").length + (current.kind === "new" ? 1 : 0),
    learning: learning.length + (current.kind === "learning" ? 1 : 0),
    review: queue.filter((i) => i.kind === "review").length + (current.kind === "review" ? 1 : 0),
  };
  const card = current.card;
  const german = <Word card={card} big />;
  const english = <span className="big">{card.back}</span>;
  const [question, answerSide] = direction === "de-en" ? [german, english] : [english, german];

  return (
    <section className="study">
      <div className="row options">
        <span className="counts">
          <span className="new" title="New">{counts.new}</span>
          <span className="learning" title="Learning">{counts.learning}</span>
          <span className="due" title="To review">{counts.review}</span>
        </span>
        <select value={direction} aria-label="Direction"
          onChange={(e) => { setDirection(e.target.value); localStorage.setItem("direction", e.target.value); }}>
          <option value="de-en">German → English</option>
          <option value="en-de">English → German</option>
        </select>
      </div>

      <div className={`flashcard ${revealed ? "flipped" : ""}`} onClick={() => setRevealed(true)}>
        {current.kind === "new" && <span className="tag">new</span>}
        <div className="side">{question}</div>
        {revealed && <>
          <hr />
          <div className="side">{answerSide}</div>
          {card.example && <em className="example">{card.example}</em>}
        </>}
      </div>

      {revealed ? (
        <div className="ratings">
          {RATINGS.map((r) => (
            <button key={r.value} className={r.cls} disabled={busy} onClick={() => answer(r.value)}>
              <span className="interval">{current.previews[r.value]}</span>
              {r.label}
            </button>
          ))}
        </div>
      ) : (
        <button className="reveal" onClick={() => setRevealed(true)}>Show answer</button>
      )}
      <div className="row footer">
        <button className="link" onClick={onDone}>Stop</button>
        <span className="muted hint">Space to show, 1–4 to answer</span>
      </div>
    </section>
  );
}

// ---------- Browse: flip through every word, no scheduling ----------

function shuffled(list) {
  const a = [...list];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

function Browse({ cards, onDone }) {
  const [direction, setDirection] = useState("de-en"); // or "en-de"
  const [shuffle, setShuffle] = useState(true);
  const [round, setRound] = useState(0);
  const order = useMemo(() => (shuffle ? shuffled(cards) : cards), [cards, shuffle, round]);
  const [i, setI] = useState(0);
  const [flipped, setFlipped] = useState(false);
  const card = order[i];

  function next() {
    setFlipped(false);
    if (i + 1 < order.length) setI(i + 1);
    else onDone();
  }
  function restart(changes) {
    changes();
    setI(0);
    setFlipped(false);
    setRound(round + 1);
  }

  const german = <div className="side"><Word card={card} big /></div>;
  const english = <div className="side"><span className="big">{card.back}</span></div>;
  const showGerman = (direction === "de-en") !== flipped;

  return (
    <section className="study">
      <div className="row options">
        <select value={direction} onChange={(e) => restart(() => setDirection(e.target.value))} aria-label="Direction">
          <option value="de-en">German → English</option>
          <option value="en-de">English → German</option>
        </select>
        <label className="check">
          <input type="checkbox" checked={shuffle} onChange={(e) => restart(() => setShuffle(e.target.checked))} />
          Shuffle
        </label>
      </div>
      <p className="muted">Card {i + 1} of {order.length}. Click the card to flip it. This doesn't change your schedule.</p>
      <div className={`flashcard ${flipped ? "flipped" : ""}`} onClick={() => setFlipped(!flipped)}>
        {showGerman ? german : english}
        {flipped && card.example && <em className="example">{card.example}</em>}
      </div>
      <div className="row">
        <button className="link" onClick={onDone}>Stop</button>
        <button onClick={next}>{i + 1 < order.length ? "Next" : "Finish"}</button>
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
      <h1>Vokabelbuch</h1>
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
