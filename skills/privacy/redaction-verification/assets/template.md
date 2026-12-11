# Release Record: Redacted Documents

## Meridian Analytics Ltd

| Field | Entry |
|-------|-------|
| **Release reference** | DSAR-2026-0214 |
| **Type of release** | Response to a data subject access request (Art. 15 UK GDPR) |
| **Recipient** | The data subject, through the secure download portal |
| **Reason for redaction** | Art. 15(4): details of one employee who handled the support tickets |
| **Redacted by** | Priya Raman, Data Protection Officer's team |
| **Checked by** | Sarah Lindqvist, Privacy Analyst |
| **Released by** | Tom Hargreaves, Data Protection Officer |
| **Date of check** | 12 March 2026 (run 1 and run 2) |

## 1. Removed Values

The values are in the restricted case folder. Only their type is recorded here.

| No. | Type | Other forms added to the list |
|-----|------|-------------------------------|
| 1 | Employee name | none needed, surname first is covered |
| 2 | Mobile number | `+44` form |
| 3 | Date of birth | none needed, written as YYYY-MM-DD |
| 4 | National Insurance number | none needed |

The list was tested on the unredacted originals: all four values were found.

## 2. Run 1, 12 March 2026, 10:20

| File | Decision | Findings |
|------|----------|----------|
| support-tickets.docx | HOLD | Name under black highlighting, National Insurance number in a tracked deletion, author name in the properties |
| data-extract.xlsx | HOLD | Hidden sheet "HR download" with 8 filled cells: name, mobile number, date of birth |
| call-note.pdf | HOLD | Name under a black box on page 1 |
| cover-letter.docx | PASS | None |

## 3. Fixes

| File | What was done | By |
|------|---------------|----|
| support-tickets.docx | Name replaced with "[third party, Art. 15(4)]", all changes accepted, tracking turned off, Inspect Document run and everything removed | Priya Raman |
| data-extract.xlsx | Visible sheet copied as values into a new workbook, old workbook discarded | Priya Raman |
| call-note.pdf | Name removed in the source document, new PDF exported | Priya Raman |

## 4. Run 2, 12 March 2026, 14:05

| File | Decision | SHA-256 (first 16 characters) |
|------|----------|-------------------------------|
| support-tickets.docx | REVIEW, cleared: 1 picture, see section 5 | 7c1e5b0a94d2f386 |
| data-extract.xlsx | PASS | e20f7719ac48b35d |
| call-note.pdf | PASS | 41b8d6c3f05a9e72 |
| cover-letter.docx | PASS | 9ad3027be61c84f5 |

## 5. Check by Eye

| Question | Answer |
|----------|--------|
| Every page opened and read | Yes, 23 pages and 1 worksheet |
| Text in pictures or scans | One screenshot in support-tickets.docx, read by Sarah Lindqvist. It shows only an error message, so it stays |
| Employee identifiable from the rest of the text | No. "Night shift lead" was also removed, because only one person holds that role |
| File sizes plausible | Yes, largest file is 212 KB |

## 6. Decision

Released on 12 March 2026 at 15:30 through the secure download portal. The files sent have the hashes in section 4. `removed.txt` and the working copies were deleted on 13 March 2026. This record is kept with the access request file for 3 years.

**Signed:** Sarah Lindqvist (check), Tom Hargreaves (release)
