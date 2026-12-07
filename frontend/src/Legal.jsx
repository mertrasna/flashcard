// Public pages at /privacy and /terms. They don't need a login, so Google
// (and anyone else) can read them. The server sends index.html for these two
// paths, and App shows this page instead of the login screen.

export const CONTACT_EMAIL = "mertrasna753@gmail.com";
const UPDATED = "7 December 2026";

export const LEGAL_PATHS = ["/privacy", "/terms"];

function Mail() {
  return <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>;
}

function Privacy() {
  return (
    <>
      <h2>Privacy policy</h2>
      <p className="muted updated">Last updated {UPDATED}</p>
      <p>
        Vokabelbuch is a small, personal app for learning German vocabulary, built and run by one
        developer. This page explains, in plain words, what it stores about you and why.
      </p>

      <h3>What we store</h3>
      <ul className="bullets">
        <li><strong>Your email address</strong>, to know which account is yours.</li>
        <li>
          <strong>If you sign up with email:</strong> a hashed version of your password (never the
          password itself).
        </li>
        <li>
          <strong>If you sign in with Google:</strong> your Google account ID and email address, and
          whether Google has verified that address. Google also shares your name and profile picture
          during sign-in, but we don't keep them.
        </li>
        <li>
          <strong>Your study progress:</strong> which cards you've reviewed, how you rated them and
          when they're due again.
        </li>
        <li><strong>Your personal decks</strong> and the cards you add to them.</li>
        <li>
          <strong>A login cookie</strong>, so you stay signed in. It's the only cookie we use. There
          are no tracking or advertising cookies.
        </li>
      </ul>

      <h3>What we don't do</h3>
      <ul className="bullets">
        <li>We don't sell, rent or share your data with anyone.</li>
        <li>We don't show ads.</li>
        <li>We don't use analytics or tracking tools.</li>
      </ul>

      <h3>Where it's kept</h3>
      <p>
        Your data is stored in a database on Microsoft Azure, which hosts the app. It's used only to
        run Vokabelbuch for you.
      </p>

      <h3>Deleting your data</h3>
      <p>
        You can delete your personal decks in the app at any time. To delete your whole account and
        everything linked to it, email <Mail /> and it will be done.
      </p>

      <h3>Questions</h3>
      <p>Write to <Mail />. If this policy changes, the date at the top changes too.</p>
    </>
  );
}

function Terms() {
  return (
    <>
      <h2>Terms of use</h2>
      <p className="muted updated">Last updated {UPDATED}</p>
      <p>
        Vokabelbuch is a free, personal project for learning German vocabulary. By using it you
        agree to these simple terms.
      </p>

      <h3>Using the app</h3>
      <ul className="bullets">
        <li>Use it to learn. Please don't try to break it, overload it or get into other people's accounts.</li>
        <li>Keep your password to yourself. You're responsible for what happens in your account.</li>
        <li>Cards you add to your personal decks are yours. Only add content you're allowed to use.</li>
      </ul>

      <h3>No guarantees</h3>
      <p>
        The app is provided as it is, for free. It's run by one person, so it may sometimes be
        offline, change or have mistakes in the vocabulary. It may also be shut down one day; if
        that happens, we'll try to give notice first.
      </p>

      <h3>Accounts</h3>
      <p>
        You can stop using Vokabelbuch at any time and ask for your account to be deleted by
        emailing <Mail />. Accounts that break these terms may be removed.
      </p>

      <h3>Privacy</h3>
      <p>How we handle your data is explained in the <a href="/privacy">privacy policy</a>.</p>

      <h3>Questions</h3>
      <p>Write to <Mail />.</p>
    </>
  );
}

export function LegalLinks() {
  return (
    <footer className="legal-links">
      <a href="/privacy">Privacy</a>
      <span aria-hidden="true">·</span>
      <a href="/terms">Terms</a>
    </footer>
  );
}

export default function Legal({ path, brand }) {
  return (
    <main className="legal">
      <header className="row">
        <a className="brand" href="/" aria-label="Vokabelbuch, home">{brand}</a>
      </header>
      <article className="sheet">
        {path === "/terms" ? <Terms /> : <Privacy />}
      </article>
      <LegalLinks />
    </main>
  );
}
