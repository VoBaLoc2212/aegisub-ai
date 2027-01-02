# Codex review smoke procedure

This documentation-only change is a controlled, reversible check of whether
a normal pull request receives a Codex review after an explicit GitHub comment.

- Leave the pull request open until the requested review is observed.
- Record the exact pull-request head and the review request and response.
- A reaction, a completed review, and a required approval are distinct events.
- Do not infer the ChatGPT account or allowance used from the GitHub bot name.
- Keep existing branch protection, CI, ADR, and security scanning unchanged.
- Do not add secrets, media, lyrics, feedback data, model weights, or new
  runtime behavior. No automatic merge is part of this check.
