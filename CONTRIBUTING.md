# Contributing

Thanks for helping. One rule comes before everything else.

## No real data, ever

Do not put real customer or company information in an issue, pull request, commit, query, scenario or screenshot.
That includes company and domain names, user names, email addresses, IP addresses, tenant, subscription and
correlation IDs, session IDs, device names and policy names, even if you think they are harmless.

If you have a real log that shows a schema problem, describe the column names and types only, never the values.

Everything in this repository uses one fictional identity: `contoso.com`, tenant
`00000000-1111-2222-3333-444444444444`, invented users, and documentation-range IP addresses only
(192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24). `python -m pipeline guard` checks this and CI fails if it finds
a violation, but the guard cannot recognise a real company name, so you are the last line of defence.

## Before you open a pull request

```
.venv/bin/pytest -q -m "not kustainer"
.venv/bin/python -m pipeline guard
FIXTURES=1 npm --prefix site run check
```

- Claims in runbook content need a source link. Mark anything derived from documentation but not verified.
- Every "close as benign" outcome needs cited evidence.
- Adding an alert or a query: see `docs/MAINTAINING.md` and `docs/HARNESS.md`.
- Third-party material: link and paraphrase. Do not copy text or code without checking its licence
  (see `docs/RESOURCES.md`).

## Licences

Code is MIT. Runbook content is CC BY 4.0. By contributing you agree your work is released under these.
