Summarize the text below for someone who has not read it.

## Text
{{payload.text}}

## How to answer
- Use the same language as the text.
- Keep the summary to three sentences at most. Do not add facts that are not in the text.
- List up to five key points, each one short sentence.
- If the text asks someone to do something, list those actions; otherwise leave the list empty.

Answer with a single JSON object, and nothing else:
{
  "title": "a few words naming what the text is about",
  "summary": "the summary, three sentences at most",
  "key_points": ["short sentences"],
  "actions": ["things someone has to do, if any"]
}
