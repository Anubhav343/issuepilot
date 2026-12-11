"""Text cleaning for issues: clean_text feeds the classifiers, embedding_text feeds the retrieval model.
strip_template removes only the Type line and HTML comments (and details blocks for embeddings); case is kept for embeddings.
"""

import re

TYPE_LINE = re.compile(
    r"^[ \t]*(?:Issue )?Type:[ \t]*(?:<b>)?(.*?)(?:</b>)?[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
CODE_FENCE = re.compile(r"```.*?```", re.DOTALL)
URL = re.compile(r"https?://\S+")
WHITESPACE = re.compile(r"\s+")


def normalize_newlines(text):
    return text.replace("\r\n", "\n").replace("\r", "\n")


def extract_declared_type(body):
    match = TYPE_LINE.search(normalize_newlines(body or ""))
    if match is None:
        return None
    return match.group(1).strip().lower() or None


def clean_text(title, body, strip_template=False):
    text = normalize_newlines(f"{title or ''}\n{body or ''}")
    if strip_template:
        text = TYPE_LINE.sub(" ", text)
        text = HTML_COMMENT.sub(" ", text)
    text = CODE_FENCE.sub(" codeblock ", text)
    text = URL.sub(" url ", text)
    return WHITESPACE.sub(" ", text.lower()).strip()


DETAILS_BLOCK = re.compile(r"<details>.*?</details>", re.DOTALL | re.IGNORECASE)


def embedding_text(title, body, strip_template=False):
    text = normalize_newlines(f"{title or ''}\n{body or ''}")
    if strip_template:
        text = TYPE_LINE.sub(" ", text)
        text = HTML_COMMENT.sub(" ", text)
        text = DETAILS_BLOCK.sub(" ", text)
    text = URL.sub(" url ", text)
    return WHITESPACE.sub(" ", text).strip()
