# Levels, chapters and words

The class follows a textbook with 8 chapters per level, so the app is organised
the same way:

```
Level (A1, A2, B1, B2, C1, C2)
  └─ Chapter 1 ... 8      one shared deck of words per chapter
       └─ words           German, English, and optional grammar
```

Everyone who logs in picks a level, then a chapter, then browses the words or
presses **Study**. The address bar shows where you are (`/#/A1/3` is A1,
chapter 3), so you can send classmates a direct link to this week's chapter.

## Who can change what

| | Logged-in user | Admin |
|---|---|---|
| See levels, chapters, built-in decks and words | yes | yes |
| Study | yes | yes |
| Add, edit, delete words | no | yes |
| Import a CSV file | no | yes |
| Rename a chapter (e.g. "Kapitel 3: Essen") | no | yes |
| Make personal decks and change their words | yes, own only | yes, own only |
| See someone else's personal deck | no | no |

The server enforces this (it answers `403` to a non-admin), not just the page,
so hiding a button is never the only protection. Who is admin is set by
`ADMIN_EMAIL`, see [AUTH.md](AUTH.md).

## The fields of a word

| Field | Required | Example | Shown as |
|---|---|---|---|
| german | yes | `Haus` | |
| english | yes | `house` | |
| gender | no | `der`, `die` or `das` | article in front, coloured: **der** blue, **die** red, **das** green |
| plural | no | `Häuser` | `das Haus (Pl. Häuser)` |
| praeteritum | no | `lief` | `laufen · lief · ist gelaufen` |
| partizip2 | no | `ist gelaufen` | (type the auxiliary too if you want to learn it) |
| example | no | `Das Haus ist groß.` | under the word, and on the back of the card |

Leave a field empty when it doesn't apply (no gender for verbs, and so on).

## CSV import

On a chapter page, an admin presses **Import CSV**, picks a file and presses
**Import**. There's a **Download a template** link on that panel.

```csv
german,english,gender,plural,praeteritum,partizip2,example
Haus,house,das,Häuser,,,Das Haus ist groß.
laufen,to run,,,lief,ist gelaufen,"Ich laufe, du läufst."
Tisch,table,der,Tische,,,
```

Rules:

- The first line is the header. Column order doesn't matter, and you can leave
  out the optional columns entirely: `german,english` alone is a valid file.
- German header names work too: `deutsch`, `englisch`, `artikel`, `präteritum`,
  `partizip ii`, `beispiel`.
- Commas, semicolons (what Excel uses in Germany) and tabs all work as separators.
- Text that contains the separator needs double quotes, like the last example above.
- It's all-or-nothing: if any row has a problem, nothing is imported and you get
  a list such as `Line 4: gender must be der, die, das or empty.` Fix the file
  and import again.
- By default the words are **added** to the chapter. Tick **Replace this
  chapter's words** to delete the chapter's current words first.
- Up to 2000 words per file.

Making the file: in Excel or Numbers, type the header in row 1 and one word per
row, then **File > Save As / Export > CSV (UTF-8)**. UTF-8 matters for ä, ö, ü and ß.

## Built-in decks for everyone

Next to the book chapters, each level can have **general decks** that come
with the app, like *Top 100*, *KI's favorites* or *Familie*. They show up on
the level page under **decks for everyone**, above the book chapters, with
their own address (`/#/A1/top-100`).

They live in the repo, not in the database:

```
backend/app/content/general/
  A1/
    decks.json         which decks, in which order, with their names
    top-100.csv        one CSV per deck, same format as the import above
    ...
  B1/                  add a folder when a level gets decks
```

```json
[
  {"slug": "top-100", "name": "Top 100", "file": "top-100.csv"},
  {"slug": "familie", "name": "Familie", "file": "familie.csv"}
]
```

On every start the app makes the database match these files
(`app/general_decks.py`). Words are matched by their German text, so fixing an
English translation, the grammar or an example keeps everyone's progress;
removing a row deletes that word and the progress on it. A deck removed from
`decks.json` stays in the database until you delete it by hand.

- Nobody can edit them in the app, not even admins: change the CSV and deploy.
- The **slug** is the deck's permanent id. Don't change it once a deck is
  live, or everyone's progress stays with the old deck. It can't be a number.
- A broken file (bad article, a word in the file twice) fails the tests, so
  Jenkins stops it before it reaches Azure.
- Written by us, not copied from the Goethe or telc lists. The Top decks
  follow general word frequency; Top 101–300 doesn't repeat Top 100.

## Personal decks

Under **My decks** on the home page, anyone can press **+ New deck** to make
their own deck: words from a film, a song, work. Personal decks have the same
fields, **Add word** and **Import CSV** as chapters, plus **Rename** and
**Delete deck**.

They are private: only the owner can see them. Not even admins can open someone
else's deck; the server answers `404 Not found` so it doesn't even reveal that
the deck exists. Limits: 100 decks per person, 2000 words per deck (chapters
too).

## Studying

Every deck has **Study now** (spaced repetition, see [STUDY.md](STUDY.md)) and
**Browse all** (flip through every word; doesn't change your schedule).

Editing a word (fixing a typo) keeps everyone's progress on it. Deleting a
word, or importing with **Replace the current words**, deletes everyone's
progress on those words, because they're gone.
