MotoShop — Offline Motorcycle Shop Inventory and POS
====================================================

MotoShop is made for ONE computer in your shop. It works fully offline.
You do not need the internet, Python, Node.js, XAMPP, Docker or PostgreSQL.
Just extract the MotoShop folder, double-click launch_motoshop.bat, and use it.

Your business data is stored in the "data" folder inside the MotoShop folder.
Keep the whole MotoShop folder together.


1. HOW TO EXTRACT MOTOSHOP
---------------------------
1. Copy the MotoShop ZIP file (for example MotoShop-v1.0.0-win64.zip) to the
   computer.
2. Right-click the ZIP file and choose "Extract All...".
3. Choose a local folder that you can write to, for example:
   C:\MotoShop   or   D:\MotoShop
   Do not run MotoShop directly from inside the ZIP file.
   Do not put it in C:\Program Files. That folder can block saving data.
4. Click "Extract". You will get a folder named "MotoShop" with these items:
   - launch_motoshop.bat   (start MotoShop)
   - restore_backup.bat    (restore a backup)
   - update_motoshop.bat   (install an update)
   - launcher.py, README.txt
   - app\       (the program files)
   - runtime\   (the bundled Python runtime)
   - data\      (your shop database, backups, logs and secret key)

Keep the folder in one place. Do not move the "data" folder to another place
unless your supplier tells you how.


2. HOW TO START MOTOSHOP
------------------------
1. Open the MotoShop folder.
2. Double-click launch_motoshop.bat.
3. A black window opens. Wait a few seconds while MotoShop prepares the
   database and starts the local server.
4. When you see "MotoShop is running at http://127.0.0.1:8000/", the shop is
   ready.
5. Keep the black window open while the shop is in use. You can minimize it.

If Windows asks for permission or shows a security warning, choose "Run" or
"More info -> Run anyway". MotoShop does not need administrator rights.


3. HOW TO OPEN MOTOSHOP IN THE BROWSER
--------------------------------------
MotoShop opens your default browser automatically. If it does not open:
1. Look at the black window for the address, usually
   http://127.0.0.1:8000/
   (If port 8000 is busy, MotoShop shows an address with another number,
   for example http://127.0.0.1:8001/. Always use the address in the window.)
2. Open Chrome, Edge or Firefox.
3. Type the address in the address bar and press Enter.

Do not open the "app" folder in the browser. Use only the address shown in
the black window.


4. HOW TO CLOSE MOTOSHOP
------------------------
1. Close the black MotoShop window (click the X), or click in the black
   window and press Ctrl+C.
2. Wait until the black window closes. This stops the local server.
3. You can close the browser at any time. Closing the browser alone does NOT
   stop MotoShop. Always close the black window when the shop is closed.

Your data is saved immediately. Closing MotoShop does not delete anything.


5. HOW TO CREATE A DESKTOP SHORTCUT
-----------------------------------
1. Open the MotoShop folder.
2. Right-click launch_motoshop.bat.
3. Choose "Send to" -> "Desktop (create shortcut)" (or "Show more options" ->
   "Send to" on Windows 11).
4. A shortcut appears on the desktop. Double-click it to start MotoShop.
   Keep the original MotoShop folder in the same place.


6. WHERE BUSINESS DATA IS STORED
--------------------------------
Everything is stored inside the MotoShop folder, in the "data" folder:

  data\db.sqlite3      Your shop database (inventory, sales, settings).
  data\backups\        Copies of the database made by MotoShop.
  data\logs\           Log files that help with support.
  data\secret_key.txt  A private file made on first start. Do not share it.

Do not delete, move or rename these files while MotoShop is running.
Do not edit data\db.sqlite3 by hand.
If you copy MotoShop to a USB drive or another computer, copy the WHOLE
MotoShop folder, including data\, so your business data goes with it.


7. HOW TO CREATE A BACKUP
-------------------------
Option A — inside MotoShop (recommended):
1. In MotoShop, open "Settings" from the left menu.
2. Click "Back Up Database".
3. MotoShop checks the copy and saves it in data\backups\.
   The newest 30 backups are kept automatically.

Option B — copy the data folder:
1. Stop MotoShop (close the black window).
2. Copy the whole data folder to a USB drive or another safe place.
3. Use a folder name with the date, for example data-backup-2026-12-22.

Backups are important. Make a backup at the end of every business day, and
copy the backups to a USB drive or another computer regularly.


8. HOW TO RESTORE A BACKUP
--------------------------
1. Close MotoShop completely (close the black window). The restore tool will
   not run while MotoShop is running.
2. Open the MotoShop folder and double-click restore_backup.bat.
3. A list of backups appears, newest first. Type the number of the backup you
   want and press Enter.
4. Type YES and press Enter to confirm.
5. MotoShop makes a safety copy of your current database first, then restores
   the backup. If anything fails, the current database is kept.
6. Start MotoShop again with launch_motoshop.bat.

The safety copy is saved in data\backups\ with a name that starts with
"pre-restore-". You can restore it the same way if you picked the wrong backup.


9. HOW TO RECEIVE AN APPLICATION UPDATE
---------------------------------------
Your supplier may send an update ZIP file (for example
MotoShop-Update-v1.0.1.zip). An update never deletes or replaces your data.

1. Close MotoShop completely.
2. Extract the update ZIP into the MotoShop folder. This creates a folder
   named "update" inside MotoShop. Do not move files by hand.
3. Double-click update_motoshop.bat in the MotoShop folder.
4. Type YES and press Enter to confirm.
5. MotoShop makes a backup of your database, keeps a copy of the old version,
   installs the update, updates the database, and tests that MotoShop starts.
   If the update fails, MotoShop automatically puts the previous version and
   your database back.
6. Start MotoShop again with launch_motoshop.bat. You can delete the "update"
   folder after a successful update.

If your supplier sends a complete new MotoShop ZIP instead of an update:
1. Close MotoShop.
2. Make a backup of your data folder (see section 7).
3. Extract the new ZIP to a new folder.
4. Copy your old "data" folder into the new MotoShop folder. Do not delete
   your old folder until you see that the new one works.


10. HOW TO PROTECT THE MOTOSHOP FOLDER
--------------------------------------
- Keep MotoShop on a local disk that you can write to, for example C:\MotoShop.
- Do not use C:\Program Files, a read-only disc, or a network folder.
- Do not run MotoShop from inside a ZIP file.
- Do not put the data folder in a cloud-synced folder (OneDrive, Dropbox,
  Google Drive), because sync programs can lock the database.
- Do not rename or edit files inside the "app" or "runtime" folders.
- Keep your backups on a USB drive or another computer. A fire, theft or broken
  disk can destroy the only copy of your shop data.
- Use a password on the Windows account of this computer. MotoShop is for
  trusted staff on this one computer only. Do not open it to the internet.
- Do not share the "data" folder or data\secret_key.txt with others.


11. WHAT TO DO WHEN MOTOSHOP FAILS TO START
-------------------------------------------
1. Check that the MotoShop folder is complete. It must contain:
   launch_motoshop.bat, launcher.py, app\, runtime\ and data\.
   If runtime\Python\python.exe is missing, extract the full MotoShop ZIP
   again. The batch file will show "the MotoShop package is incomplete".
2. Check that you extracted the whole ZIP and did not run it from inside the
   ZIP file.
3. Close other black MotoShop windows. Only one MotoShop can run at a time.
4. If a message says the database could not be updated, do NOT delete the
   database. Close the window and contact your supplier.
5. Read the last lines of data\logs\launcher.log and data\logs\server.log,
   or send them to your supplier.
6. If MotoShop still does not start, restore your latest backup with
   restore_backup.bat (section 8), or contact your supplier.
7. Never delete data\db.sqlite3 or data\backups\ to "fix" a problem. That
   deletes your shop records.


12. HOW TO CONTACT THE DEVELOPER FOR SUPPORT
--------------------------------------------
When you need help, send:
- what you were doing when the problem happened,
- the message shown on the screen,
- the files data\logs\launcher.log and data\logs\server.log,
- the date of your latest backup.

Contact details (ask your supplier to write these in):

  Supplier / Developer name: ______________________________________

  Phone / Messenger:         ______________________________________

  Email:                     ______________________________________


REMEMBER
--------
- MotoShop is for one computer and works offline.
- Double-click launch_motoshop.bat to start.
- Close the black window to stop.
- Your shop data is in the "data" folder.
- Back up every day.
