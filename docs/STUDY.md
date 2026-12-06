# Spaced repetition (FSRS)

**Study now** on a deck works like Anki. You see one side of a card, press
**Show answer** (or Space), then say how well you knew it:

| Button | Key | Means |
|---|---|---|
| Again | 1 | I didn't know it. Show it again soon. |
| Hard | 2 | I got it, but it was a struggle. |
| Good | 3 | I got it. |
| Easy | 4 | Too easy, wait longer. |

Each button shows when you'd see the card next (`1m`, `10m`, `4d`, `2mo`).

## What a session contains

1. Cards due today (ones you studied before and are now about to forget).
2. Then new cards, at most **20 new cards per deck per day**.

A new card first goes through two short steps in the same session (1 minute,
then 10 minutes). After that it "graduates" and the gaps grow: days, then
weeks, then months. If you forget a learned card (Again), it goes back to a
10-minute step and counts as a lapse.

The deck tiles show **X due · Y new** and a **learned/total** bar. "Learned"
means past the first learning steps.

"Today" means your local day: the page sends your time zone
(`X-Timezone: Europe/Berlin`), so the 20 new cards reset at your midnight.

## How it works

The scheduling maths is the `fsrs` Python package (FSRS v6, the algorithm Anki
uses by default), in `backend/app/srs.py`. For each card you study it keeps:

- **stability**: about how many days until your chance of remembering drops to 90%
- **difficulty**: how hard this card is for you, 1 to 10

It schedules each card for when you'd still remember it 90% of the time
(`desired_retention=0.9`), with a little random "fuzz" on long intervals so
cards learned together don't all come back on the same day.

Tables (migration `0003`):

- `review_states`: one row per user per card they've studied. Chapter words
  are shared, but everyone has their own row, so everyone has their own schedule.
  No row = new card for that user.
- `review_logs`: every answer ever given (rating, time, how long you looked
  at the card). Not used yet; it's the data FSRS needs to tune its settings to
  your class later (`fsrs.Optimizer`).

Look at your own progress locally:

```sql
SELECT c.front, r.state, r.reps, r.lapses, round(r.stability::numeric, 1) AS stability, r.due
FROM review_states r JOIN cards c ON c.id = r.card_id
JOIN users u ON u.id = r.user_id WHERE u.email = 'you@example.com'
ORDER BY r.due;
```

`state`: 1 learning, 2 review (learned), 3 relearning.
