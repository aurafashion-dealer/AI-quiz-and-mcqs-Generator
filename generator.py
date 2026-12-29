"""Text extraction, topic detection, question generation and validation."""
import io, json, os, random, re
from collections import Counter
from difflib import SequenceMatcher
import requests
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS as STOP


def extract_text(name, data):
    ext = name.lower().rsplit(".", 1)[-1]
    try:
        if ext == "pdf":
            import pymupdf
            text = "\n".join(p.get_text() for p in pymupdf.open(stream=data, filetype="pdf"))
            if len(text.strip()) < 100:
                raise ValueError("This PDF looks scanned or empty. Upload a text PDF or paste the text.")
        elif ext == "docx":
            import docx
            text = "\n".join(p.text for p in docx.Document(io.BytesIO(data)).paragraphs)
        elif ext == "txt":
            text = data.decode("utf-8", errors="ignore")
        else:
            raise ValueError("Unsupported file type. Use PDF, DOCX or TXT.")
    except ValueError:
        raise
    except Exception:
        raise ValueError("The file could not be read. It may be damaged or password protected.")
    return clean(text)


def clean(text):
    text = re.sub(r"-\n(?=[a-z])", "", text.replace("\r", ""))
    lines = [re.sub(r"[ \t]+", " ", l).strip() for l in text.split("\n")]
    text = "\n".join(l for l in lines if l and not l.isdigit())
    if len(text.split()) < 50:
        raise ValueError("Not enough text. Provide at least 50 words.")
    return text


def is_heading(line):
    return 2 < len(line) < 70 and len(line.split()) <= 8 and line[-1] not in ".,;?!" and line[0].isupper() | line[0].isdigit()


def sections(text, size=350):
    """Split by headings, then cap each section at about `size` words."""
    out, title, buf = [], "General", []
    def flush():
        words = " ".join(buf).split()
        for i in range(0, len(words), size):
            out.append((title, " ".join(words[i:i + size])))
        buf.clear()
    for line in text.split("\n"):
        if is_heading(line):
            flush()
            title = line
        else:
            buf.append(line)
    flush()
    return out


def keywords(text, n=40):
    words = re.findall(r"[A-Za-z][A-Za-z-]{3,}", text)
    return [w for w, _ in Counter(w.lower() for w in words if w.lower() not in STOP).most_common(n)]


def topics(text):
    found = list(dict.fromkeys(t for t, _ in sections(text) if t != "General"))
    return found or [w.title() for w in keywords(text, 8)]


def llm(passage, n, difficulty, qtype):
    """Any OpenAI-compatible chat API, configured through environment variables."""
    prompt = f"""Using ONLY the SOURCE, write {n} {difficulty} {qtype} questions.
easy = direct recall; medium = understanding; hard = application or comparison.
mcq and fill need 4 options; truefalse options are ["True","False"].
Exactly one option is correct. "evidence" is a sentence copied exactly from SOURCE.
Return only a JSON array of objects with keys question, options, answer, explanation, evidence.
SOURCE:
{passage}"""
    r = requests.post(os.environ["LLM_URL"], timeout=90,
                      headers={"Authorization": f"Bearer {os.environ['LLM_KEY']}"},
                      json={"model": os.environ["LLM_MODEL"], "messages": [{"role": "user", "content": prompt}]})
    r.raise_for_status()
    reply = r.json()["choices"][0]["message"]["content"]
    return json.loads(reply[reply.index("["):reply.rindex("]") + 1])


def offline(passage, n, difficulty, qtype, pool):
    """Fallback without an API: blank out a key term in a source sentence."""
    out = []
    sents = [s for s in re.split(r"(?<=[.!?])\s+", passage) if 8 <= len(s.split()) <= 40]
    random.shuffle(sents)
    for s in sents:
        found = [k for k in pool if re.search(rf"\b{re.escape(k)}\b", s, re.I)]
        if not found:
            continue
        # easy blanks a frequent term, hard blanks a rare one with look-alike distractors
        term = found[-1] if difficulty == "hard" else found[0]
        others = [k for k in pool if k != term and not re.search(rf"\b{re.escape(k)}\b", s, re.I)]
        if difficulty == "hard":
            others.sort(key=lambda k: -SequenceMatcher(None, k, term).ratio())
        else:
            random.shuffle(others)
        if len(others) < 3:
            continue
        sub = lambda new: re.sub(rf"\b{re.escape(term)}\b", lambda _: new, s, flags=re.I)
        if qtype == "truefalse":
            truth = random.random() < .5
            q = "True or false: " + (s if truth else sub(others[0]))
            opts, ans = ["True", "False"], str(truth)
        else:
            q = "Fill in the blank: " + sub("_____")
            opts, ans = [term] + others[:3], term
        out.append(dict(question=q, options=opts, answer=ans, explanation=f"The source says: {s}", evidence=s))
        if len(out) == n:
            break
    return out


def norm(s):
    return re.sub(r"\W+", " ", str(s).lower()).strip()


def is_valid(q, source, seen):
    try:
        opts = [norm(o) for o in q["options"]]
        return (len(opts) in (2, 4) and len(set(opts)) == len(opts) and all(opts)
                and opts.count(norm(q["answer"])) == 1 and bool(q["explanation"])
                and len(norm(q["evidence"])) > 15 and norm(q["evidence"]) in norm(source)
                and all(SequenceMatcher(None, norm(q["question"]), s).ratio() < .85 for s in seen))
    except (KeyError, TypeError):
        return False


def generate(text, n, difficulty, qtype, topic=""):
    parts = sections(text)
    if topic:
        parts = [p for p in parts if topic.lower() in (p[0] + " " + p[1]).lower()]
    if not parts:
        raise ValueError("That topic was not found in the material.")
    pool, result, seen = keywords(text), [], []
    per = max(1, -(-n // len(parts)))
    for title, passage in parts * 2:
        need = min(per, n - len(result))
        if need <= 0:
            break
        try:
            batch = (llm(passage, need, difficulty, qtype) if os.getenv("LLM_KEY")
                     else offline(passage, need, difficulty, qtype, pool))
        except (requests.RequestException, ValueError, KeyError):
            raise ValueError("The AI service failed. Check LLM_URL, LLM_KEY and LLM_MODEL, then try again.")
        for q in batch[:need]:
            if is_valid(q, passage, seen):
                seen.append(norm(q["question"]))
                q["options"] = random.sample(q["options"], len(q["options"]))
                q["topic"] = topic or title
                result.append(q)
    if not result:
        raise ValueError("No valid questions could be made. Add more detailed material.")
    return result
