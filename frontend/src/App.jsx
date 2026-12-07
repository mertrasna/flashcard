import { useEffect, useMemo, useRef, useState } from "react";
import { api, setUnauthorizedHandler } from "./api.js";
import { useTheme } from "./theme.js";
import Legal, { LEGAL_PATHS, LegalLinks } from "./Legal.jsx";
import { FUN_FACTS, factOfTheDay } from "./funFacts.js";

const LOGIN_ERRORS = {
  google: "Google sign-in didn't work. Please try again.",
  unverified: "Your Google account's email isn't verified yet.",
};

// Where you are is kept in the address bar, so refresh keeps your place, Back
// works, and you can send a classmate a link:
//   /#/A1/3        level A1, chapter 3
//   /#/A1/top-100  level A1, built-in deck "Top 100"
//   /#/my/12       your personal deck 12
function readHash() {
  const [, a, b] = window.location.hash.split("/");
  if (a === "my") return { mine: b ? Number(b) : null };
  if (b && !/^\d+$/.test(b)) return { level: a || null, slug: decodeURIComponent(b) };
  return { level: a || null, chapter: b ? Number(b) : null };
}
function go(path) {
  window.location.hash = path ? `/${path}` : "";
}

// The little open book with an ochre bookmark ribbon.
function Logo() {
  return (
    <svg className="logo" viewBox="0 0 40 40" aria-hidden="true">
      <path d="M20 11c-4-3-10-3.5-15-2v22c5-1.5 11-1 15 2z" fill="var(--sheet)" stroke="var(--ink)" strokeWidth="2.2" strokeLinejoin="round" />
      <path d="M20 11c4-3 10-3.5 15-2v22c-5-1.5-11-1-15 2z" fill="var(--sheet)" stroke="var(--ink)" strokeWidth="2.2" strokeLinejoin="round" />
      <path d="M9 15.5c2.6-.6 5.2-.3 7.5.8M9 20.5c2.6-.6 5.2-.3 7.5.8" stroke="var(--line)" strokeWidth="1.6" strokeLinecap="round" fill="none" />
      <path d="M25.5 7.5v13l2.75-2.2 2.75 2.2v-13.6c-1.9-.1-3.8.1-5.5.6z" fill="var(--accent)" />
    </svg>
  );
}

function Brand({ onClick }) {
  const inner = <><Logo /><span className="wordmark">Vokabel<em>buch</em></span></>;
  return onClick
    ? <button className="brand" onClick={onClick} aria-label="Vokabelbuch, home">{inner}</button>
    : <h1 className="brand">{inner}</h1>;
}

// Sun / moon button that switches between light and dark mode.
function ThemeToggle() {
  const [theme, toggle] = useTheme();
  const dark = theme === "dark";
  return (
    <button className="theme-toggle" onClick={toggle} title={dark ? "Light mode" : "Dark mode"}
      aria-label={dark ? "Switch to light mode" : "Switch to dark mode"}>
      {dark ? (
        <svg viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
          <circle cx="12" cy="12" r="4.5" fill="var(--accent)" stroke="var(--accent)" />
          <path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
        </svg>
      ) : (
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z" fill="currentColor" />
        </svg>
      )}
    </button>
  );
}

// A dashed "nothing here yet" box with a small drawing.
function Empty({ title, children }) {
  return (
    <div className="empty">
      <svg viewBox="0 0 48 48" aria-hidden="true">
        <rect x="9" y="12" width="30" height="22" rx="3" fill="var(--sheet)" stroke="var(--ink-soft)" strokeWidth="2" transform="rotate(-6 24 23)" />
        <rect x="11" y="15" width="30" height="22" rx="3" fill="var(--sheet)" stroke="var(--ink)" strokeWidth="2" />
        <path d="M11 21h30" stroke="var(--margin)" strokeWidth="2" />
        <path d="M17 27h14M17 31h9" stroke="var(--line)" strokeWidth="2" strokeLinecap="round" />
      </svg>
      <p><strong>{title}</strong>{children}</p>
    </div>
  );
}

function greeting() {
  const h = new Date().getHours();
  if (h < 5) return "Gute Nacht";
  if (h < 11) return "Guten Morgen";
  if (h < 18) return "Guten Tag";
  return "Guten Abend";
}

export default function App() {
  // /privacy and /terms are public: show them without checking the login.
  const path = window.location.pathname.replace(/\/+$/, "");
  if (LEGAL_PATHS.includes(path)) {
    return <Legal path={path} brand={<><Logo /><span className="wordmark">Vokabel<em>buch</em></span></>} />;
  }
  return <Notebook />;
}

function Notebook() {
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

  if (user === undefined) return <main><p className="loading">Loading...</p></main>;
  if (user === null) return <Login onLogin={setUser} />;

  const level = levels?.find((l) => l.code === place.level);
  const chapter = level?.chapters.find((c) => c.chapter === place.chapter);
  const general = level?.decks.find((d) => d.slug === place.slug);
  const mine = myDecks?.find((d) => d.id === place.mine);

  let content, crumbs = null;
  if (!levels || !myDecks) content = <p className="loading">Loading...</p>;
  else if (chapter) {
    content = <DeckView key={chapter.deck_id} deckId={chapter.deck_id} prefix={level.code} onChanged={loadAll} onError={setError} />;
    crumbs = <><button className="link" onClick={() => go(level.code)}>{level.code}</button><span>/</span><span>Kapitel {chapter.chapter}</span></>;
  } else if (general) {
    content = <DeckView key={general.deck_id} deckId={general.deck_id} prefix={level.code} onChanged={loadAll} onError={setError} />;
    crumbs = <><button className="link" onClick={() => go(level.code)}>{level.code}</button><span>/</span><span>{general.name}</span></>;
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
        <Brand onClick={() => go(null)} />
        <span className="muted email">{user.email}{user.role === "admin" && " (admin)"}</span>
        <button className="link" onClick={logout}>Log out</button>
        <ThemeToggle />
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
      <LegalLinks />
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

// A small "Did you know?" card: one fun fact in easy German, English below.
function FunFact() {
  const [i, setI] = useState(factOfTheDay);
  const fact = FUN_FACTS[i];
  return (
    <aside className="fun-fact" aria-label="Did you know?">
      <span className="emoji" aria-hidden="true">{fact.emoji}</span>
      <div>
        <span className="eyebrow">Wusstest du? · Did you know?</span>
        <p className="de" lang="de">{fact.de}</p>
        <p className="en">{fact.en}</p>
      </div>
      <button className="link" onClick={() => setI((i + 1) % FUN_FACTS.length)}>Noch einer →</button>
    </aside>
  );
}

const sum = (list, key) => list.reduce((n, x) => n + x[key], 0);
// Everything a level holds: the textbook chapters and the built-in decks.
const levelDecks = (l) => [...l.chapters, ...l.decks];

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

  const chapters = levels.flatMap(levelDecks);
  const toStudy = sum(chapters, "due") + sum(chapters, "new") + sum(myDecks, "due") + sum(myDecks, "new");

  return (
    <>
      <section className="hello">
        <h2>{greeting()}!</h2>
        <p>
          {toStudy > 0
            ? <>You have <strong>{toStudy} word{toStudy === 1 ? "" : "s"}</strong> to study today.</>
            : "Nothing due right now. Schön! Pick a chapter to learn new words."}
        </p>
      </section>

      <FunFact />

      <section>
        <h2 className="title">Choose your level</h2>
        <div className="tiles">
          {levels.map((l) => {
            const decks = levelDecks(l);
            const words = sum(decks, "card_count");
            return (
              <button key={l.code} className={`tile lvl-${l.code}`} onClick={() => go(l.code)}>
                <strong>{l.code}</strong>
                <span>{words} words</span>
                <DueBadge due={sum(decks, "due")} new={sum(decks, "new")} total={words} />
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
          <Empty title="Your own notebook">
            Words only you can see. Make a deck for words from a film, a song or work.
          </Empty>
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
  const tile = (key, path, d, number) => (
    <button key={key} className={`tile chapter lvl-${level.code}`} onClick={() => go(`${level.code}/${path}`)}>
      {number && <strong>{number}</strong>}
      <span className="name">{d.name}</span>
      <span>{d.card_count} words</span>
      <DueBadge due={d.due} new={d.new} total={d.card_count} />
      <Progress learned={d.learned} total={d.card_count} />
    </button>
  );
  return (
    <>
      {level.decks.length > 0 && (
        <section>
          <h2 className="title">{level.code}: decks for everyone</h2>
          <div className="tiles">
            {level.decks.map((d) => tile(d.deck_id, encodeURIComponent(d.slug), d))}
          </div>
        </section>
      )}
      <section>
        <h2 className="title">{level.code}: {level.decks.length > 0 ? "book chapters" : "choose a chapter"}</h2>
        <div className="tiles">
          {level.chapters.map((c) => tile(c.deck_id, c.chapter, c, c.chapter))}
        </div>
      </section>
    </>
  );
}

// ---------- One deck (chapter, built-in or personal): study, browse, and edit ----------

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

  if (!deck) return <p className="loading">Loading...</p>;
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
        <Empty title="No words yet">
          {deck.can_edit ? "Add some above or import a CSV file." : `This ${deck.kind === "chapter" ? "chapter" : "deck"} is still empty.`}
        </Empty>
      )}
      {cards.length > 8 && (
        <input className="filter" placeholder={`Search this ${deck.kind === "chapter" ? "chapter" : "deck"}`} value={filter} onChange={(e) => setFilter(e.target.value)} />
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

  if (queue === null) return <p className="loading">Loading...</p>;

  if (!current) {
    return (
      <section className="study">
        <div className="card-stage">
          <div className="flashcard finished static">
            <div className="face">
              <svg viewBox="0 0 64 64" aria-hidden="true">
                <circle cx="32" cy="32" r="26" fill="var(--accent-soft)" />
                <path d="M21 33l8 8 15-17" fill="none" stroke="var(--good)" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <span className="big">Fertig!</span>
              <span className="muted">
                {reviewed > 0 ? `You studied ${reviewed} card${reviewed === 1 ? "" : "s"}. Gut gemacht. ` : ""}
                Nothing else is due in this deck today.
              </span>
            </div>
          </div>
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

      {/* A new key for every card, so each one is dealt in fresh, face up. */}
      <div className="card-stage" key={reviewed}>
        <div className={`flashcard ${revealed ? "flipped" : ""}`} onClick={() => setRevealed(true)}>
          <div className="face front" aria-hidden={revealed}>
            {current.kind === "new" && <span className="tag">new</span>}
            <div className="side">{question}</div>
          </div>
          <div className="face back" aria-hidden={!revealed} aria-live="polite">
            {revealed && <>
              <div className="side asked">{question}</div>
              <hr />
              <div className="side">{answerSide}</div>
              {card.example && <em className="example">{card.example}</em>}
            </>}
          </div>
        </div>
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
        <span className="muted hint"><kbd>Space</kbd> to show, <kbd>1</kbd>–<kbd>4</kbd> to answer</span>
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
  const [front, back] = direction === "de-en" ? [german, english] : [english, german];

  return (
    <section className="study browse">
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
      <p className="muted">Tap the card to flip it. Browsing doesn't change your schedule.</p>
      <div className="card-stage" key={`${round}-${i}`}>
        <div className={`flashcard ${flipped ? "flipped" : ""}`} onClick={() => setFlipped(!flipped)}>
          <div className="face front" aria-hidden={flipped}>
            <span className="corner">{i + 1} / {order.length}</span>
            {front}
          </div>
          <div className="face back" aria-hidden={!flipped}>
            <span className="corner">{i + 1} / {order.length}</span>
            {back}
            {card.example && <em className="example">{card.example}</em>}
          </div>
        </div>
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
      <ThemeToggle />
      <div className="sheet">
        <Brand />
        <p className="tagline">Deutsch lernen, ein Wort nach dem anderen.</p>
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
        <p className="muted switch">
          {mode === "login" ? "No account yet? " : "Already have an account? "}
          <button className="link" onClick={() => { setMode(mode === "login" ? "signup" : "login"); setError(""); }}>
            {mode === "login" ? "Sign up" : "Log in"}
          </button>
        </p>
      </div>
      <LegalLinks />
    </main>
  );
}
