# Workflows: Redaction Verification

## Workflow 1: Check Before Release

### Phase 1: Prepare

1. Work on a copy. Keep the unredacted original in its own restricted folder.
2. Build `removed.txt` from the redaction log, one value per line: names, addresses, phone numbers, e-mail addresses, ID and account numbers, dates of birth.
3. Add other forms of the same value that appear in the source files: initials, nicknames, `+44` numbers, a former name. Write dates as `YYYY-MM-DD`.
4. Test the list: run the check on the **unredacted** original. Every value should be reported. A value that is not found is misspelt, or stands in a picture that needs a check by eye.

### Phase 2: Check the Final Files

5. Export the files in the format that will be sent. Checking the Word file and then sending a PDF made from it does not count: the PDF is a different file.
6. Run the check on all files of the release together:
   `python scripts/process.py --removed removed.txt <files>`
7. Decide per file:
   - **HOLD with `BLOCK`**: go to Workflow 2.
   - **HOLD with `NOT CHECKED`**: install `pdftotext`, remove the password, run OCR or convert the file, then run the check again. If that is not possible, do not release the file in that format.
   - **REVIEW**: a person opens the file and looks at each line. Remove the content or write down why it can stay.
   - **PASS**: continue.

### Phase 3: Look and Sign

8. Open each file and look at every page: text in pictures, logos with names, signatures, handwriting, a redaction so short that it gives the name away.
9. For a PDF, select all text, copy it into a plain text editor and read through it.
10. Compare file size and page count with what you expect. A two-page letter of 8 MB is carrying something else.
11. A second person signs the release record (`assets/template.md`).
12. Record a SHA-256 hash of each checked file and send exactly those files. Any later edit, even a new file name in the properties, means going back to step 5.
13. Delete `removed.txt` and the working copies once the release is closed.

## Workflow 2: Fix a Finding

Always fix the source and export again. Do not patch the exported file.

| Finding | Fix |
|---------|-----|
| Value on a PDF page | Remove the text in the source document and export again, or use a redaction tool that deletes text and apply the redaction |
| Redaction mark | Apply the redactions, then save as a new file |
| Text in the file that no page shows | Export again from the source, or print to a new PDF |
| Earlier versions in a PDF | Save as a new file ("Save As" or "Reduce file size"), not over the old one |
| Notes, form fields, bookmarks, properties, attachments in a PDF | Remove them with the PDF editor's "remove hidden information" function |
| Text covered with black in Word | Delete the text, type `[redacted]` or a reason code in its place |
| Tracked changes and comments | Accept or reject all changes, delete all comments, turn tracking off |
| Hidden or white text | Delete it |
| Embedded file | Replace it with a picture of the part the reader should see |
| Hidden sheet, row or column | Delete it. If formulas need it, copy the visible cells as values into a new workbook first |
| Pivot table cache | Copy the pivot table, paste it as values into a new workbook, release that one |
| Linked workbook cache | Break the links, or paste as values into a new workbook |
| Leftover text no cell uses | Save the workbook again from Excel, or copy the visible cells into a new one |
| Document properties, preview picture | File > Info > Inspect Document > Remove All, and turn off "Save preview picture" |
| File name | Rename the file |

For a small table, exporting to CSV is often the simplest fix: a CSV file has no hidden sheets, caches or comments. Export the visible sheet and check the CSV.

After the fix, run the whole check again on all files, not only on the one that failed.

## Workflow 3: A Failed Redaction Was Already Sent

1. Write down when the problem was noticed and by whom. The 72 hours in Art. 33(1) count from the moment the controller becomes aware of the breach.
2. Contain it: ask the platform to take the file down, or the recipient to delete it and confirm in writing.
3. Find out what could be read and whose data it was. Run the check on the file that was sent and keep the report.
4. Assess the risk to the people concerned and decide on notification under Art. 33 and Art. 34. Continue with the `breach-72h-notification` skill.
5. Check earlier releases made with the same tool or the same method. The same mistake is usually in those too.
6. Send the corrected file only after it has been through Workflow 1.

## Decision Points

```
[Final file ready]
      |
      v
[Run the check] --> BLOCK --------> [Fix at the source, export again] --> back to the check
      |
      +-----------> NOT CHECKED --> [Make it readable or change the format] --> back to the check
      |
      +-----------> REVIEW -------> [Person clears or removes each line]
      |                                   |
      v                                   v
    PASS ------------------------> [Look at every page] --> [Second person signs] --> [Send the hashed file]
```
