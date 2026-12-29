# Card Lister

Turn photos of your sports cards into finished eBay listings with Claude. You take the pictures and approve the price. It does the cropping, card ID, title, item specifics, description, shipping and profit math.

People keep asking for "the prompt." It isn't one prompt. It's a Claude **skill**: a folder of instructions and small scripts that Claude loads when you say "run the card lister." This is that folder.

## How it works

1. **Photos in.** Front and back of each card. It crops, straightens and strips location data.
2. **It identifies the card** and checks it against a checklist. Anything it isn't sure of gets a "check by eye" note.
3. **You get a review sheet** with a suggested price based on sold prices. Change anything. Approve or skip each card.
4. **Submit.** Approved cards can go to a Google Sheets tracker with profit math built in.
5. **Post.** One command dry-runs the batch with eBay, then lists it when you type `LIST`.
6. **Optional:** a morning task watches a folder and has a sheet waiting for you.

Nothing is ever listed until you approve it.

## You choose where comps come from

Setup asks you to pick one. You can switch later.

- **eBay sold listings.** Every card has a link to eBay's sold listings. You type in the prices you see and the sheet does the math.
- **SportsCardsPro.** Claude looks up the sold prices and fills them in, and you check them. Read [their terms](https://www.sportscardspro.com/page/terms-of-service) first. As of December 2026 they say business use needs a current Legendary subscription, and using their data in software other people can access needs their written permission. Making sure your use fits is up to you.

## Start small

Each level works without the next one.

| Level | What you get | What you need |
|---|---|---|
| 1. Review sheet | Finished listings to copy into eBay by hand | Claude |
| 2. Tracker | A sales log with profit math | Google Sheets connected to Claude |
| 3. Posting | One command to list a batch | Claude desktop app on a paid plan, Python, your own free eBay developer account |
| 4. Morning run | A sheet waiting each morning | Level 3, and a computer that's on |

## Install

1. Download **[card-lister.zip](https://github.com/orangejoe3000/sports-card-lister/releases/latest/download/card-lister.zip)**. Don't unzip it.
2. In Claude, open **Plugins** (claude.ai/plugins), choose **Add**, then **Upload plugin**, and pick the zip. If your Claude shows **Customize** instead, use Customize > Skills > Upload skill.
3. Make sure **Code execution and file creation** is on in Settings > Capabilities.
4. Start a new chat and say: **set up the card lister**

Claude asks a few questions and walks you through the rest. [SETUP.md](SETUP.md) has the same steps to read along with.

Skills can run code, so look through the files before you install this or any other skill.

## What to know first

- **Use your own eBay keys.** eBay's API license doesn't allow sharing them. Your keys and sign-in stay in a `private` folder on your computer. Type them only into the setup window, never into a chat.
- **It doesn't browse eBay.** eBay's User Agreement restricts AI bots on its site, so it never opens eBay's site for you. It posts through eBay's official API. Rules change, and this isn't legal advice, so check eBay's current terms.
- **You are the seller.** Check the card, condition, price and shipping before you approve. Start with one cheap card.
- **It's set up for US sellers on eBay.com** listing single sports cards. Fee and postage figures are estimates you can edit.

This is a free hobby project shared as is, with no promise of support. It isn't affiliated with or endorsed by eBay, SportsCardsPro, Anthropic, Google or any card company.

Built by The RPA Show.
