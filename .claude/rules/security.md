# Security rules

- Never commit `.env`, API keys, tokens, passwords, certificates, Claude session files or personal config.
  `.gitignore` covers the common cases — check `git status` before every commit anyway.
- All secrets come from environment variables / `.env`. Add new ones to `.env.example` with an empty value.
- Each team member authenticates Claude Code and any AI service with their **own** account.
  Never paste someone else's key, never share `~/.claude` or credential files.
- Do not paste secrets into prompts, issues, PRs or chat.
- Validate all external input with Pydantic models (length limits on strings).
- Frontend: build DOM with `textContent` / `createElement`. No `innerHTML` with API or user data.
- Compare tokens with `secrets.compare_digest`. Empty token = feature disabled, never "allow all".
- SQL: parameterised queries only (`?` placeholders). Never build SQL with f-strings.
- Don't expose the dev server beyond localhost (`HOST=127.0.0.1`) unless the team agrees, e.g. for the demo.
- Any data sent to an external AI API must not include personal data about real students.
