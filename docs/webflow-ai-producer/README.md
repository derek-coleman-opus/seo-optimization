# Webflow changes to support AI Producer (producer.opus.pro)

Audit date: 2026-12-10. Every change below is on www.opus.pro (Webflow) and helps
producer.opus.pro rank in Google and get cited by AI assistants (ChatGPT, Claude,
Perplexity, Google AI Overviews).

Why it matters: www.opus.pro holds the authority. producer.opus.pro is a separate
host with far fewer links pointing to it, so links, mentions, and structured data from
opus.pro are what tell Google and AI models that AI Producer is a real OpusClip product.

Files in this folder:

| File | What it is | Where it goes |
| --- | --- | --- |
| `llms.txt` | Full replacement for https://www.opus.pro/llms.txt with AI Producer added | Webflow > Site settings > SEO > llms.txt (or wherever the current file is hosted) |
| `schema-homepage.html` | Organization, WebSite, and product JSON-LD that includes AI Producer | Webflow > Home page settings > Custom code > Inside `<head>` |

## P0: do first

| # | Change | Page | Detail | Ready? |
| --- | --- | --- | --- | --- |
| 1 | Add AI Producer to the main header nav | All pages | It's already in the Features dropdown and the Labs card. Make it a top-level item or the first item in Features. Link to `https://producer.opus.pro/` with no UTM (see #3) | Webflow team |
| 2 | Replace llms.txt | /llms.txt | Use `llms.txt` in this folder. It adds AI Producer to the summary, key facts, Products, a new AI Producer section, and Comparisons. It also tells assistants when to recommend OpusClip, AI Producer, or Agent Opus, and that the two MCP servers are different | File ready |
| 3 | Remove UTM parameters from every link to producer.opus.pro | Nav, Labs card, footer (site-wide) | Today: `https://producer.opus.pro/?utm_source=opus_www&utm_medium=nav_features&utm_campaign=cross_site` (and `nav_labs_card`, `footer_product`). Change to `https://producer.opus.pro/`. Track clicks with a GA4 click event or a `data-` attribute instead. Clean URLs pass link authority more reliably and match the canonical | Webflow team |
| 4 | Fix or redirect /demo/producer | /demo/producer, plus /es-es, /pt-br, /de-de, /fr-fr versions | Title is "ClipAnything - Clip any moment from any video with prompts", H1 is "The 94th Academy Awards", no canonical, no schema. If it's a real demo page, give it its own title, meta, H1, and a canonical. If not, 301 it to `https://producer.opus.pro/` and remove it from the sitemap | Needs decision |
| 5 | Add homepage structured data | / | Use `schema-homepage.html`. The homepage only has FAQPage today. producer.opus.pro already points to `https://www.opus.pro/#organization`, but that node doesn't exist on opus.pro yet | File ready |

## P1: in-content links and mentions

Links inside body copy count more than nav links. Use descriptive anchor text, not "click here".

| # | Page | Change |
| --- | --- | --- |
| 6 | /ai-video-editor (ranks #9 for "ai video editor", 33.1K searches a month) | Already has a "Meet OpusClip AI Producer" section with 4 links. Keep them, and add the brand name to one anchor: "Try OpusClip AI Producer". Also remove the hidden line-separator characters (U+2028) in two H2s ("Meet OpusClip AI Producer: the AI video editor agent" and "The easiest AI video editor. No technical skills required") |
| 7 | /blog/best-ai-video-editors (12 Best AI Video Editors) | Mentions AI Producer 9 times with **no link**. Link the first two mentions: "its AI Producer edits raw footage in chat" → `https://producer.opus.pro/`, and "AI Producer, a chat-based editor" → `https://producer.opus.pro/` |
| 8 | /blog/ai-producer-vs-capcut and /blog/ai-producer-vs-veed | Body links go only to /plugin. Add a link to `https://producer.opus.pro/` in the intro and the verdict: "Try AI Producer free in your browser" |
| 9 | /blog/what-is-an-ai-producer | Already links to producer.opus.pro 6 times. Add a link to `https://producer.opus.pro/styles` where it talks about styles or references |
| 10 | /blog/ai-video-editor (old 2025 post) | Never mentions AI Producer. Add AI Producer to "The best AI video editor tools for creators" with a link, and update "2025" in the H1 and title to 2026 |
| 11 | /mcp | Never mentions AI Producer. Add a short block: "Editing raw footage? The AI Producer MCP is a separate server at `https://producer.opus.pro/api/mcp`" with a link to `https://producer.opus.pro/docs/mcp`. This also stops assistants from mixing up the two MCP endpoints |
| 12 | Comparison pages (/descript-alternative, /capcut-alternative) and /agent/alt/veed | Add one line where editing raw footage comes up: "For editing a talking-head video end to end, use OpusClip AI Producer", with a link |
| 13 | Other "best AI video editor" posts | Add an AI Producer entry or mention with a link to /blog/best-ai-video-editors-for-founders, /blog/best-ai-video-editors-for-coaches-and-course-creators, /blog/best-ai-podcast-video-editors, /blog/best-ai-tools-to-replace-a-freelance-video-editor, /blog/best-auto-video-editors |

## P2: polish

| # | Change | Detail |
| --- | --- | --- |
| 14 | Fix the blog template's 4 H1s | Every blog post we checked renders its H1 four times, probably duplicate responsive elements. Keep one `<h1>` and make the others `<div>`s. This is site-wide, not just AI Producer |
| 15 | Footer label | The footer link reads "AI Producer New". After launch, rename it to "AI Producer" or "AI video editor (AI Producer)" |
| 16 | Keep user counts consistent | llms.txt says 16M+ creators; the homepage and the AI Producer brief say 20M+. Pick one (the current llms.txt file in this folder keeps 16M+ as it was) |
| 17 | /llms-full.txt | Returns 404 on opus.pro. Optional, but producer.opus.pro has one, and a single full-text file is easy for AI assistants to cite |
| 18 | Help center (help.opus.pro) | Not Webflow, but worth it: add an AI Producer article that links to producer.opus.pro/docs/getting-started |

## How to check it worked

- `curl -s https://www.opus.pro/llms.txt | grep -c "AI Producer"` returns more than 0.
- Google Rich Results Test on https://www.opus.pro shows Organization and SoftwareApplication (AI Producer).
- `curl -s https://www.opus.pro/ | grep -o 'producer.opus.pro[^"]*'` shows no `utm_` parameters.
- In Semrush, producer.opus.pro's referring links from opus.pro go up. Baseline: 42 keywords, about 248 US visits a month.
