# Phase 135: a file in the email

Approach: Spec Kit (specs/040-email-attachment), Lane 1.

`email.send` takes `attach` (a step's output) and `file_name`. The bytes are made as `file.save` makes them, so a table
becomes an .xlsx with its columns in the order of the step's schema. Only values can be attached, never a path: a shared
pipeline can't send files of the computer. More than 10 MB stops the step before the mail server is asked for anything.

Tested against a mail server in the tests, not with a real mail account.
