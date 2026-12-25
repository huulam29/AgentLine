# Phase 137: PowerPoint, OpenDocument and RTF files

Approach: Direct (Lane 0: two modules, no contract changes; four kinds of files that were refused with a sentence are now
read by the same function).

`officetext.py` holds the readers; `textfiles.read_file` calls them, so Start a run and watched folders both have them.

- **.pptx**: slides in the order they are shown, each under "## Slide 3: Title", tables, speaker notes. Hidden slides are
  left out, with a note.
- **.odt, .odp, .ods**: headings, lists, tables. An .ods can also be the rows of a list. Hidden sheets are left out.
- **.rtf**: told by its first bytes, so one that is called .doc is read too.
- The limits are those of Word files: size when opened, characters, rows, and no XML with a DTD.
- Not read: charts, SmartArt, footnotes, comments. Old .ppt, .doc and .xls, and Keynote files still get a sentence that says
  what to do.

Tried on files made by macOS (.rtf, .odt), python-pptx and odfpy; not on files from PowerPoint, LibreOffice or Google Docs
themselves. Damaged files: random changes to the bytes and to the XML inside give a sentence, never an error.
