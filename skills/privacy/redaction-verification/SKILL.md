---
name: redaction-verification
description: >-
  Checks a redacted document before it is released and confirms that the removed
  personal data is really gone, not just covered. Finds text left under black
  boxes, hidden spreadsheet sheets, rows and columns, pivot table caches, tracked
  changes, comments, metadata, attachments and earlier saved versions in Word,
  Excel, PDF and text files. Covers GDPR Art. 15(4), Art. 32 and Art. 4(12).
  Activate before sending a DSAR or FOI response, court filing or published
  report. Keywords: redaction, verify redaction, hidden data, black box, document
  release, disclosure, metadata, track changes, pivot cache, PDF text layer.
license: Apache-2.0
metadata:
  author: vamsibvv
  version: "1.0"
  domain: privacy
  subdomain: privacy-engineering
  tags: "redaction, hidden-data, document-release, dsar, foi, metadata, pdf, xlsx, docx"
---

# Redaction Verification

## Overview

Redaction fails quietly. A black box in a PDF, a hidden sheet in a workbook or a deleted sentence with track changes on all look right on screen, and the data is still in the file for anyone who copies, unhides or unzips it. An automated redactor has the same problem: it can report "redacted" after changing only what a viewer shows, or after skipping text it never read.

This skill is the last step before release. It takes the **final files** and the **list of values that were supposed to be removed**, looks for each value everywhere in each file, and lists hidden content a person has to clear. It does not decide what to redact (see `dsar-processing`) and does not find new personal data (see `pii-detection-pipeline` and `pii-in-unstructured`).

## When to Use

- An access request response contains third-party data that was redacted under Art. 15(4)
- A freedom of information reply, a court filing or a report is about to be published
- A spreadsheet export or a pivot table summary leaves the organisation
- A redaction tool or an AI agent says the redaction is done

## Legal Basis

- **GDPR Art. 15(4)**: the right to a copy must not adversely affect the rights and freedoms of others, so third-party data in an access response is withheld or redacted.
- **GDPR Art. 5(1)(f) and Art. 32(1)**: personal data has to be protected against unauthorised processing. Art. 32(1)(d) asks for regular testing of the measures in place, and this check is such a test.
- **GDPR Art. 4(12), Art. 33 and Art. 34**: unauthorised disclosure of personal data is a personal data breach. A failed redaction that has gone out starts the 72-hour assessment in Art. 33(1).

Full citations and enforcement cases are in `references/standards.md`.

## Where Removed Data Survives

| File | Looks fine because | The data is still in |
|------|--------------------|----------------------|
| PDF | A black box is drawn over the text | The text layer, which can be copied or searched |
| PDF | Redaction marks were placed but not applied | The text layer, under the mark |
| PDF | The redacted version was saved on top of the old one | An earlier version kept inside the same file |
| PDF | The page itself is clean | Notes, form fields, bookmarks, properties, attachments |
| Word | Text has black highlighting | The text, unchanged |
| Word | The sentence was deleted with track changes on | The tracked deletion |
| Word | The body is clean | Comments, headers, footnotes, properties, link targets, embedded workbooks |
| Excel | The sheet, row or column is hidden | The cells, one click away |
| Excel | The source sheet was deleted | The pivot table cache, or the cache of a linked workbook |
| Excel | The cell looks empty | White text, or a number that is a date of birth |

## Running the Check

1. Write the removed values to a text file, one per line. Take them from the redaction log, not from the redacted file.
2. From this skill's folder, run the check on the exact files that will be sent:

```bash
python scripts/process.py --removed removed.txt response.docx data-extract.xlsx letter.pdf
```

3. Act on the decision for each file:

| Decision | Meaning | Next step |
|----------|---------|-----------|
| **HOLD** | A removed value is still readable (`BLOCK`), or part of the file could not be read (`NOT CHECKED`) | Fix the file at the source, export it again, run the check again |
| **REVIEW** | No removed value was found, but there is hidden content | A person looks at each line, removes it or records why it can stay |
| **PASS** | Nothing found in what the tool can read | Look at every page, then release |

The exit code is 0 only when every file passes, so the check can gate a release step.

PDF text is read with `pdftotext` (package `poppler-utils`). If it is missing, PDFs come back as `NOT CHECKED`. They are never reported as clean.

## How Values Are Matched

- Case, accents, invisible characters and line-end hyphens are ignored.
- Names are also searched surname first, and across neighbouring cells of a table row.
- Phone, account and ID numbers match with or without spaces and dashes, and without leading zeros, because Excel drops them.
- A date written as `1987-03-14` also matches `14/03/1987`, `14 March 1987` and the number Excel stores for that day.

Other forms have to be listed on their own line: nicknames, initials, `+44` numbers, a maiden name, an old address.

## Rules for AI Agents

1. Never report a document as redacted because the redaction step ran. Report the decision from this check.
2. Never turn `NOT CHECKED` into a pass. Say which file or part was not read.
3. Do not clear `REVIEW` lines yourself. List them for the person who signs the release.
4. Do not repeat removed values in chat, logs or the report. The script masks them, so quote its lines as they are.
5. Delete `removed.txt` when the release is closed. It is a list of exactly the data that had to be protected.

## What This Check Cannot See

- Text inside pictures and scans. The script counts pictures and flags pages without text. Run OCR on a copy (for example `ocrmypdf scan.pdf scan-ocr.pdf`), check the copy, and still read the page: a box that is a little too short leaves letters visible.
- Values that are not on the list. If the redactor missed a name, run `pii-in-unstructured` on the final file as well.
- People who can be identified from what is left, for example a job title in a small team.
- PDF text in a font without a usable character map. It can look like random letters to `pdftotext` and still be readable on the page.
- PowerPoint, e-mail and old binary Office files. They come back as `NOT CHECKED`: convert them first, then check the converted file.

## Integration Points

- **dsar-processing**: run after Step 6 (compile the response) and before Step 8 (deliver it).
- **employee-dsar-response**: third-party data is common in HR files and e-mail threads.
- **pii-detection-pipeline**, **pii-in-unstructured**: second pass on the final file for names nobody listed.
- **breach-72h-notification**: when a failed redaction has already been sent.

## References

- `references/standards.md`: legislation, regulator guidance and enforcement cases
- `references/workflows.md`: release procedure, how to fix each finding, what to do after a failed release
- `assets/template.md`: completed release record
