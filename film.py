"""The short film, "Sabbatical" (Web, 25 Dec 2026): its place on the site, its words and its page, /film.

Where (Web, 25 Dec 2026, 08:51): on /guide under the first line of What DeepFind is; on Kelp's sheet as a part of its own
between What DeepFind is and Why failures matter; a line in the Menu; a button on Kelp's answer. All open one box over the
page, a popover with the browser's own player (full screen included), so no page needs a script for it. The note's words:
Web, 25 Dec 2026, 08:28 to 08:52. The film shows an ORCID sign-in and a Submit button that are planned: the note says so
wherever the film is offered. The files are static/media/, held by their hashes (check_site.check_film).
"""
import html

e = html.escape
NAME = "Sabbatical, a short film"
TITLE = "Watch the short film"
SUB = "4 minutes, with sound"
PART = "The short film"
LINE = "Help yourself and the world with DeepFind."      # Web, 25 Dec 2026, 09:13, in place of "A story about ..."
NOTE = ["The research in the film is invented.",
        "For now DeepFind is focused on Alzheimer's research: signing in with ORCID and submitting failed attempts are "
        "planned and not open yet."]
WORDS = "The film in words"
FILES = {"media/sabbatical.mp4": "4bbeb2977b9989bb2d21eb0a83237fb545e8c7e79a60165596679a4ed0a005bc", "media/sabbatical.jpg": "5a5aa92cb6b8be27f8a6f30a669512bdc21d227293987b62eede6b6325f1349e"}
PLAY = '<svg viewBox="0 0 20 20" aria-hidden="true" focusable="false"><path d="M5.5 3.2l11 6.8-11 6.8z"/></svg>'
VIDEO = ('<video controls playsinline preload="none" width="1280" height="720" poster="/media/sabbatical.jpg" '
         'src="/media/sabbatical.mp4" aria-label="Sabbatical, the short film"></video>')

DESC = "Sabbatical, a four-minute film about one researcher and his AI, and what happens in it, in words."
# what is on screen, scene by scene, for a reader who cannot watch it and for a language model
SCENES = [
    "A house on a small island in a grey sea, in the rain. A researcher works there alone, among papers and drawings of "
    "waves. His phone rings. \u201cSorry. I'm on sabbatical.\u201d",
    "He opens his laptop and asks his AI what could warn of a rogue wave five minutes ahead.",
    "The AI answers at length and is sure of itself. It lists three approaches as already tried and failed, and a result of "
    "93.1%. He checks. The first reference is not found, and there is no log of the run: the figure was the AI's estimate.",
    "He takes off his glasses. He lifts the laptop over his head, stops, and puts it down.",
    "At the window he calls a friend. \u201cI might have to do all of it by hand. The AI is terrible.\u201d The friend says one "
    "word: \u201cDeepFind.\u201d He had the same problem.",
    "He opens deepfind.com, adds DeepFind to his AI and signs in with ORCID. Signing in is planned and not open yet.",
    "He asks the same question. This time his AI searches DeepFind. For \u201crogue wave\u201d no attempt is listed. Two failed "
    "attempts from machine learning are, one about choosing a model on the test set and one about judging by accuracy when the "
    "event is rare. Both are real records: DF000000043457 and DF000000045009.",
    "The AI writes a plan of eight routes, with those two ruled out. The plan is marked as the AI's own proposal, not "
    "DeepFind's. He reads it and presses Run it.",
    "Four runs fail. Each is written up as a draft of a failed attempt, and he checks each one himself.",
    "The fifth run meets its bar. The finding is his to publish: DeepFind takes only failed attempts, so it is never sent there.",
    "He submits the four failed attempts. Submitting is planned and not open yet.",
    "He breathes out and smiles. The rain has stopped. He makes coffee in the sun.",
]

CSS = """
.film{display:block;position:relative;box-sizing:border-box;width:100%;margin:1.1rem 0 .6rem;padding:0;border:0;border-radius:16px;overflow:hidden;aspect-ratio:16/9;background:#10151f;color:#fff;text-align:left;font:inherit;cursor:pointer}
.film img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;display:block}
.film .fs{position:absolute;inset:0;background:linear-gradient(transparent 45%,rgba(8,12,20,.8))}
.film .fp{position:absolute;left:18px;right:14px;bottom:16px;display:flex;align-items:center;gap:13px;font-size:1.08rem;line-height:1.25;font-weight:600}
.film .fp i{flex:none;display:flex;align-items:center;justify-content:center;width:54px;height:54px;border-radius:50%;background:#3558d6}
.film .fp svg{width:22px;height:22px;fill:#fff}
.film .fp small{display:block;color:#fff;font-size:.88rem;font-weight:400}
.film:hover .fp i{background:#2947b8}
.film:focus-visible{outline:3px solid #3558d6;outline-offset:3px}
.filmbox{position:fixed;inset:0;z-index:2147483001;width:auto;height:auto;max-width:none;max-height:none;margin:0;padding:64px 16px 16px;border:0;box-sizing:border-box;background:rgba(8,12,20,.92);color:#fff;overflow:auto}
.filmbox:popover-open{display:flex;align-items:center;justify-content:center}
.filmbox video{display:block;width:min(100%,1280px,calc((100vh - 80px)*16/9));height:auto;aspect-ratio:16/9;background:#000;border-radius:12px}
.filmbox .fx{position:absolute;top:12px;right:16px;min-height:42px;padding:0 20px;border:0;border-radius:999px;background:#fff;color:#161b2b;font:inherit;font-size:15px;font-weight:600;cursor:pointer}
.filmbox .fx:focus-visible{outline:3px solid #8fa6ff;outline-offset:2px}
""".strip()
PAGE_CSS = CSS + """
.filmp video{display:block;width:100%;height:auto;aspect-ratio:16/9;background:#000;border-radius:14px;margin:1.2rem 0 .7rem}
.filmp .filmn{font-size:.93rem;color:var(--muted)}
.filmp ol{padding-left:1.3rem}.filmp li{margin:.6rem 0}
.filmp p{max-width:68ch}
"""


def note() -> str:
    return " ".join(NOTE)


def poster(attrs: str) -> str:
    """the still with its play button; `attrs` opens the box"""
    return (f'<button type="button" class="film" {attrs}><img src="/media/sabbatical.jpg" alt="" width="1280" height="720" '
            f'loading="lazy"><span class="fs"></span><span class="fp"><i>{PLAY}</i><span>{e(TITLE)}<small>{e(SUB)}</small>'
            "</span></span></button>")


def block() -> str:
    """on /guide: the still, the note and the way to the film in words"""
    return (poster('popovertarget="filmbox"') + f'<p class="filml">{e(LINE)}</p><p class="filmn">{e(note())}</p>'
            f'<p class="filmn"><a href="/film">{e(WORDS)}</a></p>')


def box() -> str:
    """the film over the page: it plays when it opens and stops when it closes"""
    return ('<div id="filmbox" class="filmbox" popover ontoggle="var v=this.querySelector(\'video\');'
            "if(event.newState==='open'){var p=v.play();if(p)p.catch(function(){})}else v.pause()\">"
            '<button type="button" class="fx" popovertarget="filmbox" popovertargetaction="hide">Close</button>' + VIDEO + "</div>")


def body() -> str:
    return ('<div class="filmp"><h1 class="big">Sabbatical</h1>' + f'<p class="lede">{e(LINE)}</p>' + VIDEO + f'<p class="filmn">{e(note())}</p>'
            + f"<h2>{e(WORDS)}</h2><ol>" + "".join(f"<li>{e(s)}</li>" for s in SCENES) + "</ol>"
            '<p><a href="/guide">How DeepFind works</a></p></div>')


def og(url: str) -> str:
    """what a shared link to /film shows"""
    return ('<meta property="og:type" content="video.other"><meta property="og:site_name" content="DeepFind">'
            '<meta property="og:title" content="' + NAME + ' | DeepFind">'
            f'<meta property="og:description" content="{e(DESC, quote=True)}"><meta property="og:url" content="{e(url)}">'
            '<meta property="og:image" content="https://deepfind.com/media/sabbatical.jpg">'
            '<meta property="og:image:width" content="1280"><meta property="og:image:height" content="720">'
            '<meta name="twitter:card" content="summary_large_image">')
