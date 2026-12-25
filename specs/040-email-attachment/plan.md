# Implementation Plan

`email.send` gets `attach` (a value, like `text`) and `file_name`. The bytes come from `everyday._content`, which
`file.save` uses. `integrations/email.message` takes `(name, bytes)`. The catalog gives the form its two fields.
