# Guided setup

Walk the seller through one level at a time. Each level works on its own, so stop wherever they're happy. Tell them this first:

| Level | What they get | What it takes |
|---|---|---|
| 1. Review sheet | Photos in, finished listings out, posted by hand with copy buttons | A few questions |
| 2. Tracker | Approved cards logged to a Google Sheet with profit math | Google Sheets connected to Claude |
| 3. Posting | One command puts the approved batch on eBay | A free eBay developer account, Python, the Claude desktop app |
| 4. Morning run | New photos in a folder become a sheet each morning | Level 3, a paid Claude plan, a computer that's on at that time |

Ask a few questions at a time and wait for answers. Never do a step inside someone's eBay account for them.

## Level 1: Review sheet

Ask for these, offering the default for each:

1. Store name and eBay username. A tagline if they want one.
2. City and state, and ZIP, that listings ship from.
3. Lowest price they'll ever list at (default 1.99).
4. Shipping for ungraded cards up to 19.99: eBay Standard Envelope, free to the buyer by default, or turn it off.
5. Shipping for everything else: USPS Ground Advantage, 5.50 to the buyer by default. Their usual label cost, for the profit estimate.
6. Handling time in business days (default 1).
7. Returns: accepted or not, how many days (eBay offers 30 or 60), and who pays return shipping. Default: 30 days, buyer pays. This is their call.
8. Whether they have a **flat** combined shipping rule on eBay. If so, its exact name.
9. **Where their comps come from.** Ask this one by itself, using the wording in `comps.md`. It's their decision, so don't fill in a default.

Start from `lister/settings.example.json`, fill in their answers, and show them the result in plain words. The fee figures are estimates; ask them to check eBay's current fees for their account. Save it as `settings.json` in `CARD_LISTER` if their computer is linked. Otherwise save it to the Project, or give them the file to attach next time.

Then run one card with them, start to finish. Don't go on to Level 2 before they've seen a sheet.

## Level 2: Tracker

1. Give them `assets/tracker-template.xlsx`. They upload it to Google Drive, open it, and choose **File > Save as Google Sheets**. The connector can't write to the Excel version.
2. They connect Google Sheets to Claude and send you the new sheet's link.
3. Take the ID from the link (between `/d/` and `/edit`). Read `Cards!A1:W1` to confirm it works, then set `tracker.enabled` to true and `tracker.spreadsheetId` in settings.
4. The first time they press Submit on a sheet, the page asks permission to use Google Sheets. They choose Allow.

## Level 3: Posting

Tell them up front: about 20 to 30 minutes, once. eBay sometimes takes a day to approve a new developer account.

1. **Folder.** Create `Documents/Card Lister` and put in it everything from this skill's `lister` folder, their `settings.json`, and an empty `batches` folder. If their computer is linked, ask for access to Documents once and do it for them. If not, send them the files.
2. **Python.** In PowerShell or Terminal: `python --version` (`python3` on a Mac). It needs 3.8 or newer. If it's missing, they install it from python.org, ticking **Add Python to PATH** on Windows, and open a new window.
3. **Developer account.** They join at developer.ebay.com with the account they sell from. It's free. Everyone needs their own: eBay's license doesn't allow sharing keys.
4. **Production keys.** Under Application Keysets they create a **Production** keyset, not Sandbox. eBay asks about account deletion notifications first. This tool doesn't store other eBay users' data, so if that's also true of anything else they'd use the keyset for, the exemption for apps that don't persist eBay data applies. They answer that themselves.
5. **RuName.** Under User Tokens for the Production keyset: get a token via your application, add a redirect URL, keep OAuth on and eBay's default accept page, save, and copy the RuName.
6. **Run setup.** In PowerShell:
   ```
   cd "$HOME\Documents\Card Lister"
   python card_lister.py setup
   ```
   On a Mac: `cd ~/Documents/"Card Lister"` then `python3 card_lister.py setup`. It asks for the keys, opens eBay to sign in, confirms the account, then asks before adding business policies for their shipping, returns and payment. They type keys into that window only, never into this chat.
7. **First post.** Do one low-value card. After it goes live, have them check shipping, returns, photos and condition on eBay before posting more.

If they later change shipping, handling or returns in settings, they run `python card_lister.py policies`. The tool refuses to list until they do.

## Level 4: Morning run

Read `morning-run.md`.

## When something goes wrong

| What they see | What to do |
|---|---|
| `python` isn't recognized | Reinstall Python with Add to PATH ticked, open a new window, or try `py card_lister.py ...` |
| "eBay refused the sign-in request" | The code expired or a key is wrong. Run `python card_lister.py login` and paste the address within 5 minutes. If it repeats, run `keys` again and check they're Production keys |
| Policy errors mentioning business policies | eBay can take up to a day after turning them on. Run `policies` again |
| Standard Envelope rejected | Their account may not offer it. Set `envelope.enabled` to false and run `policies` |
| "may already be live" | The connection dropped mid-listing. They check active listings on eBay first. If the card is not there, they run the `retry` command it shows |
| Sign-in expired | It lasts about 18 months. Run `login` again |

To disconnect: delete `Card Lister/private`, and remove the app under the eBay account's third-party permissions.
