import pytest
import generator as gen

TEXT = """Photosynthesis
Plants use chlorophyll inside chloroplasts to capture energy from sunlight every day.
The process converts carbon dioxide and water into glucose and releases oxygen gas.
Respiration
Cells break down glucose inside mitochondria to release energy for growth and repair.
Oxygen is required for aerobic respiration, which produces carbon dioxide and water.
Fermentation allows some organisms to release energy when oxygen is not available."""

def test_questions_valid_unique_and_grounded(monkeypatch):
    monkeypatch.delenv("LLM_KEY", raising=False)
    qs = gen.generate(gen.clean(TEXT), 4, "easy", "mcq")
    assert qs and len({q["question"] for q in qs}) == len(qs)
    for q in qs:
        assert q["options"].count(q["answer"]) == 1 and len(set(q["options"])) == 4
        assert gen.norm(q["evidence"]) in gen.norm(TEXT)

def test_bad_files():
    for name, data in [("a.exe", b"x"), ("a.txt", b""), ("a.pdf", b"broken")]:
        with pytest.raises(ValueError):
            gen.extract_text(name, data)

LONG = gen.clean(TEXT)

def test_docx_and_txt_extraction():
    import io, docx
    d = docx.Document()
    for line in TEXT.split("\n"):
        d.add_paragraph(line)
    buf = io.BytesIO()
    d.save(buf)
    assert "chlorophyll" in gen.extract_text("a.docx", buf.getvalue())
    assert "mitochondria" in gen.extract_text("a.txt", TEXT.encode())

def test_scanned_pdf_is_rejected():
    import pymupdf
    pdf = pymupdf.open()
    pdf.new_page()
    with pytest.raises(ValueError, match="scanned or empty"):
        gen.extract_text("scan.pdf", pdf.tobytes())

def test_topics_and_long_text_sections():
    assert gen.topics(LONG) == ["Photosynthesis", "Respiration"]
    assert all(len(p.split()) <= 350 for _, p in gen.sections("word " * 1000))

@pytest.mark.parametrize("level", ["easy", "medium", "hard"])
@pytest.mark.parametrize("kind", ["mcq", "truefalse", "fill"])
def test_every_level_and_type(monkeypatch, level, kind):
    monkeypatch.delenv("LLM_KEY", raising=False)
    qs = gen.generate(LONG, 3, level, kind)
    assert qs and all(q["options"].count(q["answer"]) == 1 for q in qs)

def test_unknown_topic_and_invalid_question():
    with pytest.raises(ValueError):
        gen.generate(LONG, 2, "easy", "mcq", "Astronomy")
    bad = dict(question="Q?", options=["a", "a", "b", "c"], answer="a", explanation="x", evidence="not in source text")
    assert not gen.is_valid(bad, LONG, [])
