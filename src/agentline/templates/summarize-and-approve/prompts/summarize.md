Summarize the text below for someone who has not read it.

## Text
{{payload.text}}

{{#payload.feedback?}}
## Feedback on an earlier try
A person rejected the last summary of this text and said:

{{payload.feedback}}

Follow this feedback in your new answer.
{{/payload.feedback?}}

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
