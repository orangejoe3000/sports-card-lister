# Setup walkthrough

Say **"set up the card lister"** to Claude and it will take you through this. These are the same steps in writing.

## Level 1: Review sheet (about 10 minutes)

1. Install the skill ([README](README.md#install)).
2. Say **set up the card lister**. Have these ready: store name, city and ZIP you ship from, lowest price you'd ever list at, how you ship, your return policy, and where you want comps from: eBay sold listings or SportsCardsPro ([how they differ](README.md#you-choose-where-comps-come-from)).
3. Attach the front and back of one card and say **run the card lister**.
4. On the sheet, enter the sold prices you see on eBay, or check the ones Claude found, and choose Approve.
5. Open "Title and description to copy" and paste them into a new eBay listing.

Photo tips: plain dark background, card filling most of the frame, no glare. Name files `Card_Front` and `Card_Back`.

## Level 2: Tracker (about 5 minutes)

1. Get `tracker-template.xlsx` from the `card-lister/assets` folder and upload it to Google Drive.
2. Open it and choose **File > Save as Google Sheets**. Use that new copy.
3. Connect Google Sheets in Claude, then paste the sheet's link into the chat and say **use this as my tracker**.
4. The first time you press Submit on a review sheet, choose **Allow**.

Don't type in the shaded columns. They're formulas.

## Level 3: Posting to eBay (about 30 minutes, once)

You need the Claude desktop app and Python 3.8 or newer.

1. **Make the folder.** Create `Card Lister` inside Documents. Ask Claude to put the lister files there, or copy everything from `card-lister/lister` yourself. It also needs your `settings.json` and an empty folder named `batches`.
2. **Check Python.** Open PowerShell and run `python --version`. If it isn't found, install it from python.org and tick **Add Python to PATH**.
3. **Join the eBay Developers Program** at developer.ebay.com with the account you sell from. It's free. Approval can take a day.
4. **Create a Production keyset** (not Sandbox). eBay asks about account deletion notifications first. Read the choices and pick the one that's true for you.
5. **Create a RuName.** In User Tokens for that keyset, add a redirect URL, keep OAuth on, and save.
6. **Run setup:**

   ```powershell
   cd "$HOME\Documents\Card Lister"
   python card_lister.py setup
   ```

   On a Mac, open Terminal and run `cd ~/Documents/"Card Lister"`, then `python3 card_lister.py setup`.

   It asks for your keys, opens eBay so you can sign in, and asks before adding shipping, return and payment policies to your account.
7. **Post one cheap card first:**

   ```powershell
   python card_lister.py post 2026-12-26-a
   ```

   Use your batch's name. You'll see eBay's dry run, and nothing goes live until you type `LIST`. Then open the listing and check the shipping, returns, condition and photos.

If you change shipping or returns in your settings, run `python card_lister.py policies`.

## Level 4: Morning run (about 10 minutes)

1. Pick the folder you'll drop photos in. A Google Drive folder on your computer means phone photos get there by themselves.
2. Tell Claude: **set up the morning card run**, with the folder and the time.
3. Open the new task in the desktop app and allow the folders if it asks.
4. Try it with one card.

Your computer has to be on and awake with the Claude desktop app open. The morning run only builds the review sheet. It never lists anything.

## If you get stuck

Run `python card_lister.py setup-check`. It shows what's missing and never prints your keys, so you can paste the result to Claude.

| Message | Fix |
|---|---|
| `python` isn't recognized | Reinstall Python with Add to PATH ticked, or try `py card_lister.py setup` |
| eBay refused the sign-in request | Run `python card_lister.py login` and paste the address within 5 minutes |
| Business policies aren't set up | Wait a day after turning them on, then run `python card_lister.py policies` |
| This card may already be live | Check your active listings, then use the `retry` command it shows |

## Remove it

Delete the `Card Lister` folder, remove the app's access in your eBay account settings, and remove the skill in Claude.
