Write a precise spec for this feature, for an engineer who will build it without asking you.

## Feature
{{payload.feature}}

{{#payload.feedback?}}
## Feedback on an earlier try
A person rejected the last result for this feature and said:

{{payload.feedback}}

Follow this feedback in your new answer.
{{/payload.feedback?}}

Read the repository first: follow its conventions. Answer with JSON:
{"title": "...", "summary": "...", "requirements": ["..."], "acceptance": ["testable criteria"], "out_of_scope": ["..."]}
