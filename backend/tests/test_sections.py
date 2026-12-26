import pytest
from extractors.sections import detect_sections

NOTE = """
DISCHARGE INSTRUCTIONS:
Take lisinopril 10mg daily.

FOLLOW UP:
See your doctor in 2 weeks.

RETURN PRECAUTIONS:
Return to ER if chest pain worsens.
"""

def test_detects_discharge_section():
    sections = detect_sections(NOTE)
    assert any(s["category"] == "discharge_instructions" for s in sections)

def test_detects_follow_up_section():
    sections = detect_sections(NOTE)
    assert any(s["category"] == "follow_up" for s in sections)

def test_section_has_text():
    sections = detect_sections(NOTE)
    dis = next(s for s in sections if s["category"] == "discharge_instructions")
    assert len(dis["text"]) > 0

def test_no_sections_returns_empty():
    sections = detect_sections("This note has no headers.")
    assert sections == []


DISCHARGE_SUMMARY = """
Discharge Medications:
lisinopril 10 mg PO daily

Hospital Course:
Patient admitted for pneumonia, improved on antibiotics.

Impression:
Pneumonia, resolving.

A/P:
Continue antibiotics.

Plan:
Follow up in 1 week.
Return to ER for worsening symptoms.
"""

SOAP_NOTE = """
CC:
Shortness of breath.

Objective:
BP 130/80. HR 88.

Assessment and Plan:
Hypertension, controlled.
"""

def test_detects_discharge_medications():
    sections = detect_sections(DISCHARGE_SUMMARY)
    assert any(s["category"] == "medications" for s in sections)

def test_detects_hospital_course():
    sections = detect_sections(DISCHARGE_SUMMARY)
    assert any(s["category"] == "hpi" for s in sections)

def test_detects_impression():
    sections = detect_sections(DISCHARGE_SUMMARY)
    assert any(s["category"] == "assessment_plan" for s in sections)

def test_detects_ap_shorthand():
    sections = detect_sections(DISCHARGE_SUMMARY)
    assert any(s["category"] == "assessment_plan" for s in sections)

def test_detects_plan_as_own_category():
    sections = detect_sections(DISCHARGE_SUMMARY)
    assert any(s["category"] == "plan" for s in sections)

def test_soap_objective_maps_to_vitals():
    sections = detect_sections(SOAP_NOTE)
    assert any(s["category"] == "vitals" for s in sections)

def test_soap_cc_maps_to_chief_complaint():
    sections = detect_sections(SOAP_NOTE)
    assert any(s["category"] == "chief_complaint" for s in sections)

def test_soap_assessment_and_plan():
    sections = detect_sections(SOAP_NOTE)
    assert any(s["category"] == "assessment_plan" for s in sections)


@pytest.mark.parametrize("text,expected_category", [
    ("Home Medications:\nlisinopril 10 mg PO daily", "medications"),
    ("Current Medications:\nlisinopril 10 mg PO daily", "medications"),
    ("Meds:\nlisinopril 10 mg PO daily", "medications"),
    ("Interval History:\nPatient improved.", "hpi"),
    ("Reason for Visit:\nChest pain.", "chief_complaint"),
    ("Physical Exam:\nBP 130/80.", "vitals"),
    ("Vital Signs:\nBP 130/80.", "vitals"),
    ("When to Return:\nReturn if fever develops.", "return_precautions"),
    ("Follow-up:\nSee your doctor in 2 weeks.", "follow_up"),
    ("Problem List:\n1. Hypertension", "assessment_plan"),
])
def test_section_aliases(text, expected_category):
    sections = detect_sections(text)
    assert any(s["category"] == expected_category for s in sections)


def test_impression_in_prose_not_a_section():
    """'impression' in prose should not create a section."""
    sections = detect_sections("My clinical impression is that the patient is improving.")
    assert not any(s["category"] == "assessment_plan" for s in sections)

def test_no_duplicate_assessment_plan_section():
    """'Assessment and Plan:' should produce exactly one section, not two."""
    note = "Assessment and Plan:\nHypertension controlled."
    sections = detect_sections(note)
    ap_sections = [s for s in sections if s["category"] == "assessment_plan"]
    assert len(ap_sections) == 1
    # Section text should not start with "and Plan:"
    assert not ap_sections[0]["text"].startswith("and")
