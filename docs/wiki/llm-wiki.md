# LLM Wiki: How This Wiki Is Kept

Adapted from Andrej Karpathy's "LLM Wiki" idea file. This page is the rulebook for the coding agent that maintains `docs/wiki`.

## The idea

Most AI document tools re-read raw files on every question and build nothing up. An LLM wiki is different:

- The agent reads each source once and writes what it learned into a set of linked markdown pages.

- When a new source arrives, the agent updates the existing pages. It notes where new facts contradict old ones.

- Knowledge builds up over time instead of being re-derived on every question.

Humans pick the sources and ask the questions. The agent does the bookkeeping: summaries, cross-links, filing, and keeping pages consistent.

## Three layers

1. Raw sources: the documents and data files the wiki is built from. The agent reads them but never edits them. In this repo: the code, the workbooks in `data/scenarios`, and the team's decisions.

2. The wiki: the markdown pages in `docs/wiki`. The agent owns them. It creates pages, updates them, and keeps links and facts consistent.

3. The schema: the rules for how the wiki is kept. In this repo: this page and `CLAUDE.md`.

## Operations

### Ingest

Run after a non-trivial task, or when a new source arrives.

1. Read the source.

2. Write or update the pages it touches. One source may touch several pages.

3. Flag any contradiction with what a page said before.

4. Update [index.md](index.md) if a page was added or removed.

5. Add an entry at the bottom of [log.md](log.md).

### Query

1. Read [index.md](index.md) to find the relevant pages.

2. Read those pages and answer, citing them.

3. If the answer is worth keeping, such as a comparison or an analysis, file it as a new page.

### Lint

A periodic health check. Look for:

- contradictions between pages,

- claims that newer facts have replaced,

- pages that nothing links to,

- important ideas mentioned but without their own page,

- missing links between pages.

## The two special files

- index.md is the catalog. It lists every page with a link and a one-line summary. The agent updates it on every ingest and reads it first on every query.

- log.md is the history. New entries go at the bottom, and old ones never change. Each entry heading starts the same way, so the log is easy to search:

      ## [2026-12-19] ingest | Subject

## Why it works

The hard part of keeping a wiki is the upkeep, not the reading or thinking. People abandon wikis because upkeep grows faster than value. An agent does not get bored and can update many pages in one pass, so the wiki stays current.
