import { useEffect, useMemo, useState } from "react";
import { api, setUnauthorizedHandler } from "./api.js";

const LOGIN_ERRORS = {
  google: "Google sign-in didn't work. Please try again.",
  unverified: "Your Google account's email isn't verified yet.",
};

// Where you are is kept in the address bar, e.g. /#/A1/3 = level A1, chapter 3.
// So refresh keeps your place, Back works, and you can send a classmate a link.
function readHash() {
  const [, level, chapter] = window.location.hash.split("/");
  return { level: level || null, chapter: chapter ? Number(chapter) : null };
}
function go(level, chapter) {
  window.location.hash = level ? (chapter ? `/${level}/${chapter}` : `/${level}`) : "";
}

export default function App() {
  // undefined = still checking, null = logged out, object = logged in
  const [user, setUser] = useState(undefined);
  const [place, setPlace] = useState(readHash);
  const [levels, setLevels] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    setUnauthorizedHandler(() => setUser(null));
    api.me().then(setUser).catch(() => setUser(null));
    const onHash = () => { setPlace(readHash()); setError(""); };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const loadLevels = () => api.listLevels().then(setLevels).catch((e) => setError(e.message));
  useEffect(() => { if (user) loadLevels(); }, [user]);

  async function logout() {
    await api.logout().catch(() => {});
    setError("");
    setLevels(null);
    setUser(null);
  }

  if (user === undefined) return <main><p className="muted">Loading...</p></main>;
  if (user === null) return <Login onLogin={setUser} />;

  const level = levels?.find((l) => l.code === place.level);
  const chapter = level?.chapters.find((c) => c.chapter === place.chapter);

  let content;
  if (!levels) content = <p className="muted">Loading...</p>;
  else if (chapter) content = <ChapterView key={chapter.deck_id} level={level} chapter={chapter} onChanged={loadLevels} onError={setError} />;
  else if (level) content = <ChapterList level={level} />;
  else content = <LevelList levels={levels} />;

  return (
    <main>
      <header className="row">
        <h1 onClick={() => go(null)}>Flashcards</h1>
        <span className="muted">{user.email}{user.role === "admin" && " (admin)"}</span>
        <button className="link" onClick={logout}>Log out</button>
      </header>
      {level && (
        <nav className="crumbs">
          <button className="link" onClick={() => go(null)}>Levels</button>
          <span>/</span>
          {chapter ? <button className="link" onClick={() => go(level.code)}>{level.code}</button> : <span>{level.code}</span>}
          {chapter && <><span>/</span><span>Kapitel {chapter.chapter}</span></>}
        </nav>
      )}
      {error && <p className="error">{error}</p>}
      {content}
    </main>
  );
}

function LevelList({ levels }) {
  return (
    <section>
      <h2 className="title">Choose your level</h2>
      <div className="tiles">
        {levels.map((l) => {
          const words = l.chapters.reduce((sum, c) => sum + c.card_count, 0);
          return (
            <button key={l.code} className="tile" onClick={() => go(l.code)}>
              <strong>{l.code}</strong>
              <span>{words} words</span>
            </button>
          );
        })}
      </div>
    </section>
  );
}

function ChapterList({ level }) {
  return (
    <section>
      <h2 className="title">{level.code}: choose a chapter</h2>
      <div className="tiles">
        {level.chapters.map((c) => (
          <button key={c.deck_id} className="tile chapter" onClick={() => go(level.code, c.chapter)}>
            <strong>{c.chapter}</strong>
            <span className="name">{c.name}</span>
            <span>{c.card_count} words</span>
          </button>
        ))}
      </div>
    </section>
  );
}

// ---------- One chapter: browse, study, and (admins) edit ----------

const EMPTY = { front: "", back: "", gender: "", plural: "", praeteritum: "", partizip2: "", example: "" };

function ChapterView({ level, chapter, onChanged, onError }) {
  const [deck, setDeck] = useState(null);
  const [cards, setCards] = useState([]);
  const [studying, setStudying] = useState(false);
  const [editing, setEditing] = useState(null); // card id, "new", or null
  const [importing, setImporting] = useState(false);
  const [filter, setFilter] = useState("");

  const load = () => Promise.all([api.getDeck(chapter.deck_id), api.listCards(chapter.deck_id)])
    .then(([d, c]) => { setDeck(d); setCards(c); })
    .catch((e) => onError(e.message));
  useEffect(() => { load(); }, []);
  const reload = () => { load(); onChanged(); };

  async function save(card) {
    try {
      if (editing === "new") await api.createCard(chapter.deck_id, card);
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
    const name = prompt("Chapter title", deck.name);
    if (!name || !name.trim()) return;
    await api.renameDeck(deck.id, name).catch((e) => onError(e.message));
    reload();
  }

  if (!deck) return <p className="muted">Loading...</p>;
  if (studying) return <Study cards={cards} onDone={() => setStudying(false)} />;

  const q = filter.trim().toLowerCase();
  const shown = q ? cards.filter((c) => `${c.front} ${c.back}`.toLowerCase().includes(q)) : cards;

  return (
    <section>
      <div className="row">
        <h2>{level.code} · {deck.name}</h2>
        {deck.can_edit && <button className="link" onClick={rename}>Rename</button>}
        <button disabled={cards.length === 0} onClick={() => setStudying(true)}>Study {cards.length} words</button>
      </div>

      {deck.can_edit && (
        <div className="row admin-bar">
          <button className="secondary" onClick={() => { setEditing("new"); setImporting(false); }}>+ Add word</button>
          <button className="secondary" onClick={() => { setImporting(!importing); setEditing(null); }}>Import CSV</button>
        </div>
      )}
      {importing && <CsvImport deckId={deck.id} hasCards={cards.length > 0} onDone={() => { setImporting(false); reload(); }} />}
      {editing === "new" && <CardForm initial={EMPTY} onSave={save} onCancel={() => setEditing(null)} submitLabel="Add word" />}

      {cards.length === 0 && (
        <p className="muted">No words in this chapter yet.{deck.can_edit && " Add some above or import a CSV file."}</p>
      )}
      {cards.length > 8 && (
        <input className="filter" placeholder="Search this chapter" value={filter} onChange={(e) => setFilter(e.target.value)} />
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
        <a href={TEMPLATE} download="chapter-template.csv">Download a template</a>
      </p>
      <div className="row">
        <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files[0] || null)} />
        {hasCards && (
          <label className="check">
            <input type="checkbox" checked={replace} onChange={(e) => setReplace(e.target.checked)} />
            Replace this chapter's words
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

// ---------- Study mode ----------

function shuffled(list) {
  const a = [...list];
  for (let i = a.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}

function Study({ cards, onDone }) {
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
      <p className="muted">Card {i + 1} of {order.length}. Click the card to flip it.</p>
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
