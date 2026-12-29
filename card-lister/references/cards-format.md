# cards.json

```json
{
  "batchId": "2026-12-26-a",
  "batchDate": "Dec 26, 2026",
  "cards": [
    {
      "id": "c1",
      "title": "2024 Example Chrome Sam Sample Refractor RC #101 Rockets",
      "player": "Sam Sample", "sport": "Baseball", "team": "Springfield Rockets",
      "year": "2024", "season": "2024", "set": "Example Chrome", "cardNumber": "101",
      "subset": "", "parallel": "Refractor", "serial": "", "features": ["Rookie"],
      "graded": false, "condition": "Near Mint or Better",
      "idConfidence": "High",
      "verify": ["Tilt it under a light to confirm Refractor"],
      "photoFlags": [],
      "summary": "200 to 800 characters of plain text",
      "about": "2 to 4 sentences",
      "conditionNote": "Clean corners in the photos. Please see the photos for condition.",
      "specifics": {"Sport": "Baseball", "Player/Athlete": "Sam Sample", "Features": ["Rookie", "Refractor"]},
      "excludeWords": ["xfractor", "raywave"],
      "comps": [],
      "price": null,
      "notes": [],
      "photos": ["card01_1_front.jpg", "card01_2_back.jpg"]
    }
  ]
}
```

- `batchId`: today's date plus a letter. Check `CARD_LISTER/batches` so an ID is never reused.
- `player`, `set` and `cardNumber` must be spelled the way they appear in the title and specifics.
- `parallel`: `Base` when it's base.
- Graded cards: `"graded": true` with `grader` (PSA, BGS, SGC, CGC...), `grade` ("10") and `cert`, and no `condition`.
- `excludeWords`: other parallels of the same card, so the sold search leaves them out.
- `comps`: follow `comps.md`. Only sales the seller gave you, or looked up from the source they chose: `{"price": 4.25, "date": "Dec 20", "source": "eBay, from seller", "url": ""}`.
- `price`: leave null so the sheet suggests one from the sold prices. Fill it only if the seller named a price.

The sheet suggests the highest price ending in .49 or .99 (only .99 from 10 dollars up) that is no more than 10% above the middle sold price, and never below the seller's floor.
