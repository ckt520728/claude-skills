# Pitfalls (measured in the reference build: nursing-home fall / vertebral-fracture defence, 104 scanned pages)

## A. Reading the medical record

1. **AI reference drafts invent confident specifics.** Claims that were refuted against the scans:
   - a "history of falling spells" (no source);
   - an X-ray showing "new L2/L5 fractures, old T12/L1 lesions" (the radiology report named only an L5 wedge deformity, with no "new");
   - a Barthel assessment "in neurology" (it was orthopaedics + rehab);
   - ICU bed "108" (it was I08);
   - "aspiration pneumonia" (the record says bilateral pneumonia);
   - "severe osteoporosis" (never diagnosed);
   - "outpatient, never admitted" (the op note says "sent to ward").

   Treat every AI-written line as a lead.
2. **The radiology report and the clinician's note can disagree.** The clinic note said "x ray: fr. of L5 and L2", the radiologist reported only L5, and the operation note gave "20% height loss of L2 and L5". Quote each document as written, and never merge them into one "the X-ray showed".
3. **Check dates of death against every later document.** The patient died months before a "clinic visit" at which she supposedly "self-reported" the injury. The later visit was a self-pay request for a diagnosis certificate, and its S/O/A was copied word for word from an old note (even "wound: dry, VAS:7"). The official hospital reply letter repeated the false premise. Always ask: *who was physically present, and is the clinical text new or carried forward?*
4. **Copy-forward EMR text looks like a fresh finding.** Identical S/O/A blocks across visits mean "carried forward". Diff consecutive notes before citing one as evidence of the patient's state that day.
5. **ICD "initial encounter" codes don't mean a new injury.** Pubic/ischial fracture codes "initial encounter" and "TA" (traffic accident) on the disputed visit referred to a fracture operated on years earlier. The nursing admission form listed the date and hospital. Look for the old-injury history in nursing assessments and in incidental radiology lines ("s/p internal fixation").
6. **Nursing and ER notes hold the decisive lay facts.** Examples: where the patient was found, who called the family ("the caregiver called the son, who was in another city"), and the patient's own words ("無跌倒及撞擊到"). Clinicians' summaries drop these.
7. **Two chart numbers for one patient** (an old number and a new one after re-registration). Search both, or you miss the later episodes (death, certificate request).
8. **Fall-risk forms can help or hurt.** An unchecked "fall in past year" box is useful. A documented fall history would argue foreseeability against a care facility.
9. **Scans have no text layer.** pypdf returns 0 characters. Don't OCR-guess. Read the images in ≤20-page chunks and note the hand-written 卷頁 from each page corner, which is what the court cites.

## B. Legal drafting

10. **Don't make medical-causation arguments you can't source.** "Outpatient local-anaesthesia kyphoplasty proves it wasn't major trauma" is weak and was contradicted by "sent to ward". Turn it into an appraisal question.
11. **Hospital opinions "依臨床經驗" without cited records** can be challenged. Quote the letter's own admission ("具體之時點本院實難判斷").
12. **Burden of proof framing (民訴§277)** beats speculative alternative causes. Show the gap in the plaintiff's proof; don't over-prove a theory of your own.
13. **Unknown complaint scope**: if you don't know whether death or the ICU stay is claimed, cover them briefly, write the related appraisal questions as conditional ("如原告就…亦有主張"), and flag them for deletion.
14. **The defence theory depends on user-only facts** (e.g. the date the resident left the facility). Ask, then leave a bracketed placeholder for the exact date and list it in the handoff checklist.
15. **Follow the previous brief's caption and 聲明 exactly.** Don't add new relief such as 訴訟費用 unless the lawyer wants it.
16. **Public repo / external tools**: case names, ID numbers and record text never leave the case folder. Skills and wrap-ups must be de-identified.

## C. Tooling (Windows, Google Drive paths with CJK)

17. **CJK paths print as mojibake in Git Bash Python stdout** (`saved Output/���...`). The file is fine. Verify with `ls` or Glob, and set `sys.stdout.reconfigure(encoding='utf-8')` in scripts.
18. **No LibreOffice, but Word is installed**: render with Word COM (`ExportAsFixedFormat(path, 17)`), and `ComputeStatistics(2)` gives the page count.
19. **`doc.add_page_break()` before the 附表 made a blank page** when the body ended exactly at the bottom of a page. Use `paragraph_format.page_break_before = True` on the 附表 title.
20. **python-docx table widths are ignored unless autofit is off** and every cell width is set. Otherwise the party name wraps in the caption.
21. **East-Asian font must be set on `w:eastAsia`** (`rPr.rFonts.set(qn('w:eastAsia'), '標楷體')`) on both the style and each run. `font.name` alone leaves CJK in the default font.
22. **Citation-check regex**: 卷頁 lists use `、`, `至` and `-`. A naive regex reports false "not in ledger" misses, so confirm each by hand before trusting the diff.
23. **Plan mode first, then batch the AskUserQuestion calls** (facts in one call, strategy in another, up to 4 questions each). This saves round trips compared with strict one-at-a-time grilling, and each question still carries a recommendation.
24. **ASCII `"` inside JSON content strings breaks parsing.** Use 「」 for quotations in `brief.json`. Chinese legal text uses 「」 anyway.
