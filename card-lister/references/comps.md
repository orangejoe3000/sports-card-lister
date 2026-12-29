# Comps: the seller's choice

## Ask this during setup

Give both options the same weight and wait for an answer. Don't recommend one.

> **How do you want to get sold prices for your cards?**
>
> **A. eBay sold listings.** Each card on your review sheet has a link to eBay's sold listings. You look, type in the prices you see, and the sheet suggests a price. It takes a minute or so per card.
>
> **B. SportsCardsPro.** I look up each card's sold prices there and fill them in. You check them on the sheet. Before you pick this, read their terms: https://www.sportscardspro.com/page/terms-of-service. As of December 2026 they say business use of their price data needs a current Legendary subscription, and that the data can't be used in software other people can access without their written permission. Whether your use fits is between you and them.

Save the answer as `comps.source`: `ebay` or `sportscardspro`. They can change it any time by telling you. If they ask whether B is allowed for them, tell them what the terms say and point them to SportsCardsPro. Don't answer yes or no for them.

## If they chose eBay

Leave `comps` as an empty list. Never open eBay's website yourself. If they paste sold prices or a screenshot into the chat, use those, with `"source": "eBay, from seller"`.

## If they chose SportsCardsPro

Look up only the cards in this batch.

1. **Find the page.** Search the web, limited to sportscardspro.com, for `YEAR SET PLAYER PARALLEL #NUMBER`. The year, set, player, card number and parallel must all match. A different color, "Mojo," "Shock" or numbered version is a different card. Base cards have no parallel in brackets.
2. **Read the sold table** for the right version: Ungraded for raw cards, or the same grader and grade for slabs. Where a sale shows two prices, use the lower one, which is the accepted offer.
3. **Keep** sales from the last 90 days, up to the 10 most recent. **Drop** lots, reprints, damaged cards, other parallels, and graded sales when the card is raw. Drop a price more than double or less than half the middle price only after checking that it's a mismatch.
4. **Record** each sale you keep: `{"price": 4.25, "date": "Dec 20", "source": "SportsCardsPro", "url": "the card's page"}`. Copy prices exactly. Never estimate one or fill a gap.
5. **Fewer than 3 sales?** Add a `verify` note: "Only N recent sales found, so check the price."

If there's no page for the card, or the site doesn't load or asks for proof of being human, leave `comps` empty, add a `verify` note, and let the seller use the eBay link. Don't look for a way around it.

This data is for the seller's own pricing. Keep the review sheet private, and don't put SportsCardsPro prices or links in the listing.
