"""/privacy: what DeepFind keeps about the people who use it (release gate E2, 20 Dec 2026).

Text approved by Web, 20 Dec 2026, 19:42 ("leave it how it is for now approved"). Logging the words of searches to improve
answers is planned, not built (decisions-20dec); when it is built, this page says so first, before anything is kept.
The checker's sentence: Web, 21 Dec 2026, 21:30 ("Add the privacy statement"); the page had named only the searched names.
"""
import html

e = html.escape

TITLE = "Privacy | DeepFind, the library of failed attempts"
DESC = "What DeepFind keeps about the people who search it and read its records: nothing of its own."
PARAS = [
    "DeepFind asks for no account, sets no cookies, keeps nothing in your browser and runs no analytics or advertising.",
    "A search typed on the site is part of the page's address (/search?q=…); an AI app using DeepFind's connector sends "
    "the names it searches in its request. If the app uses the hallucination checker, it also sends the text of the "
    "answer being checked. DeepFind's own code stores none of it.",
    "deepfind.com is served by Vercel, which keeps records of requests (time, method, address and response) for a limited "
    "time under its own privacy policy; words typed into the site's search are part of the address, so they are in those "
    "records.",
    "DeepFind's records hold no personal data about the people who read them.",
]
VERCEL = "https://vercel.com/legal/privacy-policy"
CSS = """
.priv p{margin:.6rem 0 0;max-width:68ch}
"""


def body() -> str:
    return ('<div class="priv"><h1 class="big">Privacy</h1>' + "".join(f"<p>{e(p)}</p>" for p in PARAS)
            + f'<p><a href="{e(VERCEL)}">Vercel\'s privacy policy</a></p></div>')
