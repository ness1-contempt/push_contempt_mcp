"""AEO and GEO rules for writing the blog articles.

AEO (Answer Engine Optimization): write so that answer engines and voice assistants
can extract the answer. GEO (Generative Engine Optimization): write so that
generative AIs (ChatGPT, Perplexity, Gemini) understand and cite the shop and its
products. Only the rules that apply to an article's TEXT are here; those about the
site (llms.txt, structured data, reviews, speed) have nothing to do with the article.

The text is inside the package and reads no file: it holds on any installation.
It is returned by `leggi_brief_blog` and `contesto_blog` when the `ottimizza_aeo_geo`
option is on in the brief.
"""

REGOLE_AEO_GEO = """\
AEO and GEO rules for this article (they add to the others; if a rule would push \
you to write something unverified, the rule of not inventing always wins).

AEO - make the text "extractable" by answer engines and voice assistants:
1. At least half of the H2/H3 subheadings are real questions that the user asks, \
with What, How, Which, Why, How much, Where (e.g. "How long does the battery of ... \
last?").
2. Right under each question write the answer in a SINGLE <p> paragraph of 40-60 \
words, which stands on its own (never "as said above") and starts with a definition \
or a direct answer. The details come after.
3. For procedures, steps and lists of items use real lists (numbered <ol> for steps, \
<ul> for lists). For comparisons use a real HTML table (<table>, <thead> for the \
headings, <tbody> for the data), never an image.
4. Close with a frequently asked questions section: 3-5 pairs of question (H3) and \
short answer (<p>). Do not write JSON-LD or scripts: the structured data is handled \
by the SEO plugin.
5. The first paragraph sums up in two sentences what the article is about and who it \
is for.

GEO - be understood and cited by generative AIs:
6. Non-trivial content: besides the technical data (which is already on the product \
page and which everyone repeats) add a "Who it is for" section and concrete use \
cases, with the limits honestly stated. An original point of view is worth more than \
a rewritten product page.
7. Statistics, numbers and expert quotes increase the chances of being cited, but \
ONLY if they are real, verifiable and with the source linked. Never invent them or \
round them by eye.
8. Write the name of the shop, the brand and the product in full and always the same \
way (model, version, capacity), with no vague pronouns in place of the name: that \
way the AI understands which entity is being talked about.
9. Cite and link authoritative external sources (manufacturer, institutions, \
publications): AIs trust texts that lean on sources.

Outside the article (do not put them in the text): llms.txt, JSON-LD structured \
data, reviews, site speed, mentions on external sites.
"""
