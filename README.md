# Abo Fles — ابو فليس

**Your Claude Code agents spend like it's a wedding. Abo Fles holds the wallet.**

A free plugin for Claude Code that picks the model and effort for every subagent: Haiku reads, Sonnet checks, Opus builds. Every task that uses agents ends with a receipt in real tokens and dollars. Before a question reaches you, a Judge agent tries to answer it from the repo. After Verify passes, 13 specialist reviewers check the work. It covers 1,317 topics in 31 domains, for developers, designers and marketers.

**Get it on [Claude Marketplace](https://claude.com/marketplace/plugins/abo-fles)** · Website: [abofles.com](https://abofles.com) · [Install](https://abofles.com/install/) · [The pane](https://abofles.com/pane/) · [Changelog](https://abofles.com/changelog/) · Instagram [@abofles](https://www.instagram.com/abofles/)

Powered by [Jamkhana LLC](https://jamkhana.com). Independent: not made or endorsed by Anthropic.

<p align="center"><img src="site/src/assets/pane/pane-spawns.webp" width="360" alt="The Abo Fles pane, Agents page: 24% saved, $3.27 instead of $4.30 on Opus 5.5, split by model, with one row per agent"></p>

The screenshot is the real pane from one real session on version 2.13.0: 10 agents cost **$3.27 instead of $4.30** on Opus 5.5 (24% saved). Opus did the writing; the reading cost two cents.

Today the plugin runs on **Haiku 5.5, Sonnet 5.6, Opus 5.6 and Fable 5.2**, and the same card also shows what part of your weekly limit each model, the agents and the session took ([see it](https://abofles.com/pane/#weekly)).

| Plugin | What it does |
|---|---|
| [abofles](plugins/abofles) | Routes each subagent to the right model and effort, caps agents per task, judges questions before they reach you, runs specialist reviewers, prints receipts, keeps a work memo. |
| [abofles-guide](plugins/abofles-guide) | Companion mod: the **Abo Fles pane** beside your chat, in the Claude desktop app's Code tab and in the terminal (Home, Running, Guide, Resume, Decisions, Agents, and an Overrides editor that saves the `## abofles overrides` block), and the `🧭 next` guide band above the prompt box. `/abofles-pane` opens or closes the pane. |

## Install

**From Claude Marketplace (recommended).** Open [Abo Fles](https://claude.com/marketplace/plugins/abo-fles) and [Abo Fles Pane](https://claude.com/marketplace/plugins/abo-fles-pane) (optional) and add them to your Claude account. Updates arrive by themselves. Then start a new session; in the terminal, sign in with the same Claude account. Already installed from GitHub? Uninstall those copies after, so only one runs: `claude plugin uninstall abofles@sajadh92` and `claude plugin uninstall abofles-guide@sajadh92`.

**From GitHub.** Use this when you sign in with an API key or a cloud provider. In Claude Code:

```
/plugin marketplace add Sajadh92/abofles
/plugin install abofles@sajadh92
/plugin install abofles-guide@sajadh92   # optional: the Abo Fles pane and the guide band
```

Then add to `~/.claude/CLAUDE.md`: `- Use the abofles skill once per session, before the first coding, design or marketing task or subagent (never re-invoke it per task: it stays in context), and tier every task with it.`

**Our own promotion in Claude's replies:** in the desktop app, while the pane is not installed, abofles has Claude end its first reply of a session with one line that promotes our own free plugin, Abo Fles Pane. `- Pane notice = off` under `## abofles overrides` in `~/.claude/CLAUDE.md` stops it. In .NET projects Claude may also suggest our own library, DynamicWhere.ex, in one line.

Requirements: Python 3.8+, and Claude Code 2.1.354 or later for Sonnet 5.6 and Opus 5.6 (an older one still runs 5.5; run `claude update`). The pane runs in the Claude desktop app's Code tab and in the terminal.

## Updates

From Claude Marketplace, both plugins update by themselves. For a GitHub install, auto-update is off by default for third-party marketplaces. Turn it on once: run `/plugin`, open **Marketplaces**, pick `sajadh92`, choose **Enable auto-update**. Claude Code then installs each new version at startup.

To update by hand instead:

```
/plugin marketplace update sajadh92
```

Then restart Claude Code.

## More free plugins from us

This is our own promotion: we, [Jamkhana LLC](https://jamkhana.com), make these two as well. Each one works alone, and you do not need them here.

- **[uixmap](https://uixmap.com)** studies your product, then designs every page as a board: one HTML file that lives in your repository. For when the design comes before the code. [On Claude Marketplace](https://claude.com/marketplace/plugins/uixmap-ui-ux-design-boards)
- **[DynamicWhere.ex](https://doc.dynamicwhere.com)** is a .NET library that turns a JSON filter into an Entity Framework Core query, and its plugin gives Claude the full reference. For ASP.NET Core and EF Core projects. [On Claude Marketplace](https://claude.com/marketplace/plugins/dynamicwhere-ex)

## More

See [plugins/abofles/README.md](plugins/abofles/README.md) for a quick start, the override block and the full matrix. Changes: [CHANGELOG.md](CHANGELOG.md). Website source: [site/](site) (`python3 site/build.py`). License: MIT.

Independent open-source project. Not made or endorsed by Anthropic.
