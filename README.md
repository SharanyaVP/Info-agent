Here's the full agent — it scrapes specific trusted URLs directly (RSS feeds, blog pages, CISA advisories) rather than doing a generic web search, then uses Claude to synthesize and rank what matters. I'll write it in Python since it's the most natural fit for this kind of pipeline, with a Node.js version noted too.
Here's what's in the package and how it works:
What the agent actually does:

Pulls RSS/Atom feeds directly from 14 trusted sources — no generic web search
Also pulls recent posts from 8 trusted X accounts via Nitter RSS (no API key needed)
Filters everything to only items from the last 9 hours so you get fresh content each run
Passes the raw items to Claude, which selects the 6–8 most important, groups them into "Agentic AI & LLMs" and "Security & Advisories", and writes a tight expert-level brief
Sends a formatted HTML + plain-text email
Sources wired in by default:
CategorySourcesResearch labsAnthropic, OpenAI, DeepMind, Google Security BlogSecurity firmsProject Zero, Trail of Bits, Krebs on Security, SchneierGovernmentCISA Advisories, NIST NVD, NCSC (UK)JournalismThe Register, Ars Technica, Wired (security feeds)X accountsKarpathy, LeCun, Altman, Stamos, CISA, Tavis Ormandy, Miessler, MS Security
