// Short, true fun facts in easy German (A2-B1) for the "Did you know?" card on
// the home screen. To add one, append { emoji, de, en } to the list. The card
// shows a different fact each day, and "Noch einer" steps to the next one.
export const FUN_FACTS = [
  { emoji: "🐝", de: "Hummeln heben ein Bein, wenn sie sich gestört fühlen.", en: "Bumblebees lift a leg when they feel disturbed." },
  { emoji: "🐙", de: "Ein Oktopus hat drei Herzen.", en: "An octopus has three hearts." },
  { emoji: "🦦", de: "Seeotter halten sich beim Schlafen manchmal an den Pfoten.", en: "Sea otters sometimes hold paws while they sleep." },
  { emoji: "🍌", de: "Bananen sind Beeren, aber Erdbeeren sind keine.", en: "Bananas are berries, but strawberries aren't." },
  { emoji: "🦩", de: "Flamingos sind rosa, weil sie kleine Krebse und Algen fressen.", en: "Flamingos are pink because they eat tiny shrimp and algae." },
  { emoji: "🦥", de: "Ein Faultier kann bis zu 40 Minuten die Luft anhalten.", en: "A sloth can hold its breath for up to 40 minutes." },
  { emoji: "🎲", de: "Wombats machen Häufchen in Würfelform.", en: "Wombats make cube-shaped poop." },
  { emoji: "🍞", de: "In Deutschland gibt es mehr als 3.000 Brotsorten.", en: "Germany has more than 3,000 kinds of bread." },
  { emoji: "🐿️", de: "Eichhörnchen vergessen viele Nüsse. So wachsen neue Bäume.", en: "Squirrels forget many of their nuts. That's how new trees grow." },
  { emoji: "🍯", de: "Honig wird fast nie schlecht.", en: "Honey almost never goes bad." },
];

// Same fact all day, a new one tomorrow.
export function factOfTheDay(date = new Date()) {
  const day = Math.floor(Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / 86400000);
  return day % FUN_FACTS.length;
}
