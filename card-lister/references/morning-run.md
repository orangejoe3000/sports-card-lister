# Morning run

A scheduled task that looks in one folder each morning and builds a review sheet from any new photos. It never lists anything.

Before setting it up, check that Level 3 works and one batch has gone through by hand. Then ask for:

- The folder they drop photos in. A Google Drive or other synced folder works well, because phone photos land there by themselves. Save it as `photos.watchFolder` in settings.
- What time, and their time zone.

They name photos `Something_Front` and `Something_Back`. Create a `Done` subfolder in the watch folder.

Create a recurring scheduled task that requires their computer, with access to the watch folder and `Documents/Card Lister`, using this prompt with the CAPITALS filled in:

```
You are the morning card lister for STORE NAME. Today's date is in TIME ZONE.

1. Look in WATCH FOLDER for new photos: image files directly in that folder. Ignore subfolders. If there are none, stop and send nothing.
2. Pair photos by name (_Front and _Back, any case). If names don't pair, look at the images and pair only when you are sure both sides are the same card. Leave the rest where they are.
3. Load the card-lister skill and follow Steps 1 to 7 for up to MAX pairs. Settings are in CARD LISTER FOLDER. Use the batch ID DATE-m, or DATE-m2 if that exists.
4. Save cards.json, settings.json, the finished photos and the untouched originals in CARD LISTER FOLDER/batches/BATCH-ID.
5. Only after the sheet exists and step 4 is confirmed saved, move the photos you used into WATCH FOLDER/Done. Never delete a photo.
6. Send one short message: how many cards, which need a check by eye, any photos you couldn't pair, how many are waiting for tomorrow, and the sheet.

Never list, change or end anything on eBay during this run. If the seller approves the sheet and replies "list them" here, follow Step 8 of the skill.
If the computer or a folder can't be reached, say so in one line.
```

Tell them:

- The computer has to be on, awake and online with the Claude desktop app open at that time.
- In the desktop app, open the task once and allow the folders if it shows a warning.
- Do one test run with two photos before relying on it.
