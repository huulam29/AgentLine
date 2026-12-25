# Phase 103: space used

Approach: Direct (a read-only look, one section in Settings).

`storage.py` and `GET /api/app/storage`: how much room the data takes, by kind, in the app's words. Names and
sizes only; links aren't followed; a look ends after five seconds and then says "At least". The ledger and
the pipelines folder count wherever they are kept, and so do the copies made before an update or a restore.
Settings > General > Space used asks for it on a click. Nothing is deleted from here: the text says where to.

Also: two links that were too small to tap on a phone.

Found on the way: the address follows the open Settings tab (a reload opened Models again), the tab strip shows
the open tab on a phone, and the key name box in General has a label.
