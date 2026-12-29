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
