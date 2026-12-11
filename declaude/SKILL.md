---
name: declaude
description: Use when a page or document written by Claude is about to be published or shared and the user asks to "de-Claude", "declaude", strip AI-sounding prose, or run the copy-editor pass; also when prose has maxims, "not X but Y" pivots, colon reveals, or puffery, or when a list of proposed rewrites is in hand and about to be applied to a page.
---

# Declaude

Copy-editor pass that finds sentences that sound like a language model wrote them and proposes plainer rewrites. **The editor is codex running the newest GPT Astra model at `max` reasoning effort.** One Gemini model through the `agy` CLI can add a second list. Facts, numbers, names, quotes and labels are never changed.

## Required output

**Your report contains this table: one row per item in `codex.json`, plus one per item in `gemini.json` that codex did not flag (when that list was run), including every item you rejected.**

| # | Where | Tell | Verdict | Why |
|---|---|---|---|---|
| 1 | first six words of the paragraph | n | applied | one line |
| 2 | … | n | applied (changed) | what you changed in the model's rewrite and why |
| 3 | … | n | cut | what the paragraph still claims without the sentence |
| 4 | … | n | rejected | which Keep rule it broke |

Every item gets a row. The four verdicts are the only ones: `applied`, `applied (changed)`, `cut`, `rejected`.

Under the table, one line headed **Spotted, not fixed** listing anything wrong with the page that was not on any model's list, or `none`.

## Model rule (non-negotiable)

The editor is always **codex, the newest GPT Astra model, reasoning effort `max`** (Javier, 2026-12-07: "You must use codex Astra max"). The model is resolved at run time from `codex debug models`, never a version typed from memory: `run_declaude.py` takes the highest `gpt-<version>-astra` that offers `max`. Not Sol, not whatever `~/.codex/config.toml` names, not `high`. A version named in a repo note, a changelog or a previous run is memory too: resolve it again.

The Gemini list is optional and never replaces codex. `agy` dropped the Flash and Pro names (2026-12-07: Gemini 4 Hydrogen, Carbon, Neon) and the new names carry no version to sort by, so the script does not guess one: pass `--gemini <id>` with an id copied from `agy models` in this run, picking the fast family as `agy changelog` currently describes it. One Gemini model is enough. On 2026-12-07 Hydrogen XHigh (232 s) and Neon XHigh (504 s) returned nearly the same list; Astra `max` found more, and Gemini's rewrites were often the smaller change.

## Steps

1. Extract the visible text to `copy-for-review.txt` in a fresh work dir (for HTML: `innerText` via the CDP Chrome, not the source; for a PDF: `pdftotext -enc UTF-8`, then see the PDF rows under Gotchas).
2. Copy `declaude-prompt.md` from this skill dir beside it and edit the first paragraph so it names the page and its readers; add page-specific tells to the list if you saw any.
3. `python <skill dir>/run_declaude.py <workdir> [--gemini <id>]` (runs from anywhere; paths are made absolute). It refuses to run while the prompt still has a `[PLACEHOLDER]`, resolves the Astra model, and runs `codex exec` at effort `max` with both files inline on stdin, in the read-only sandbox (it needs no tools). Writes `codex.json` (plus `codex.events.jsonl` and `codex.err`) and prints the items. With `--gemini <id>` it then runs that model through `agy` (`--add-dir <workdir> --new-project`, absolute paths in the prompt, a nonce, `--print-timeout 12m`, `--dangerously-skip-permissions` so agy can read the two files without an interactive prompt) and writes `gemini.json`. `--dry-run` prints the resolved model and the commands only; `--only codex|gemini` runs one side. Astra at `max` took 11 minutes on a 26 KB paper, so run it in the background. Old `*.json` in the workdir are overwritten, so keep one workdir per page version.
4. Review every item yourself and give each one a row in the table above. Start from codex's rewrite; where Gemini flagged the same sentence, compare the two and take the smaller change that keeps every fact. Reject any rewrite that adds a fact, romanises a name, hardens a SECONDARY claim, or edits a table row.
5. Apply with a script whose replacements assert the original string occurs exactly once; re-check tag balance; publish. When the document is someone else's (a paper, a PDF), nothing is applied: the verdicts become a ranked list of issues and fixes for the author, and `applied` means "on the list".

## An empty rewrite is a deletion, not a rewrite

When an item's `rewrite` field is empty, the model is asking you to cut the sentence. Before you cut it, read the paragraph without it and write down what the paragraph now claims — that sentence goes in the row's **Why** cell.

If what is left no longer makes the paragraph's point — no reason to prefer one street over the other, no reason the place is worth the trip — the sentence was carrying the argument. Say it plainly instead of cutting it, and mark the row `applied (changed)`.

The judgement lines are what this catches: "the one that matters", "which is the whole of it", "the one worth your time". They are on the tells list because they are usually a knowing aside. When the paragraph offers no other reason for its recommendation, that aside **is** the recommendation, and the tells list is not a licence to delete it.

## Scope: the list, and nothing else

Edit the sentences the models flagged. Anything else wrong with the page — a line that appears twice, a non-sequitur, a stale price, a dangling callback — goes on the **Spotted, not fixed** line with the text left alone.

A sentence that appears twice is not a duplicate to tidy up; both occurrences stay. Deciding a line is a copy-paste leftover and dropping it is a content edit, and it reaches the page inside a diff the user thinks is a style pass.

## Gotchas (each cost a run)

| Symptom | Cause | Fix |
|---|---|---|
| Output edits a different document | `agy` reads from its remembered workspace, not cwd | `--add-dir <abs dir> --new-project`, absolute paths in the prompt |
| Identical output from two models | `agy` response cache on the prompt string | nonce in the prompt (the script adds one) |
| Empty JSON after 5 min | default `--print-timeout 5m` | `--print-timeout 12m` |
| 35 KB prompt fails | Windows command-line limit | agy reads the files from disk; codex gets them on stdin (the script does both) |
| `no gemini-*-flash-high model in agy models` | agy renamed its lineup, the old resolver is gone | `--gemini <id>` copied from `agy models` |
| codex cannot read the two files | its Windows sandbox has rejected shell commands (see the `delegate` skill) | give it nothing to run: both files inline on stdin (the script does) |
| PDF text has `permeationcell`, `highexertion` | `pdftotext` drops the hyphen at a line break | compare with the PDF and put the hyphens back before the run, or the models flag them as typos |
| `copy-for-review.txt` will not decode as UTF-8, or equations are boxes | `pdftotext` writes Word's math-font letters as surrogate pairs and loses the subscripts | decode with `surrogatepass`, replace the glyphs with plain names (Ret, h_fg), and tell the prompt to ignore tables and equation lines |

## Common mistakes

- Trusting a model's `original` string to match HTML: tags break matches; match on the text and fall back by hand.
- Judging a rewrite by its length. Longer is fine when the plain version needs the words; padding is not. A fragment restored to a sentence usually grows.
- Running the pass before the content is final; every later edit needs a re-run on the changed paragraphs.
