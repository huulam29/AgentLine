Plan this change in {{request.repo}}:

{{request.task}}

Done when: {{request.done_when}}

{{#payload.feedback?}}
## Feedback on an earlier try
A person rejected the last plan and said:

{{payload.feedback}}

Follow this feedback in your new answer.
{{/payload.feedback?}}

Answer with JSON: {"summary": "<one paragraph>", "steps": ["<step>", ...]}.
