# Standards and Regulatory References: Redaction Verification

## Primary Legislation

### GDPR: Regulation (EU) 2016/679

- **Article 4(12)**: a personal data breach is "a breach of security leading to the accidental or unlawful destruction, loss, alteration, unauthorised disclosure of, or access to, personal data transmitted, stored or otherwise processed". Releasing a file with data that was meant to be removed is an unauthorised disclosure.
- **Article 5(1)(f)**: integrity and confidentiality. Personal data is processed with appropriate security, including protection against unauthorised or unlawful processing.
- **Article 5(2)**: accountability. The controller has to be able to show compliance, which is why the release record is kept.
- **Article 15(4)**: "The right to obtain a copy referred to in paragraph 3 shall not adversely affect the rights and freedoms of others."
- **Article 32(1)(d)**: "a process for regularly testing, assessing and evaluating the effectiveness of technical and organisational measures for ensuring the security of the processing".
- **Article 32(2)**: unauthorised disclosure is one of the risks to take into account when choosing the level of security.
- **Article 33(1)**: notification to the supervisory authority without undue delay and, where feasible, within 72 hours of becoming aware of the breach, unless it is unlikely to result in a risk to people.
- **Article 34(1)**: communication to the data subjects without undue delay when the risk to them is likely to be high.

The UK GDPR keeps the same article numbers.

## Regulatory Guidance

### ICO: Disclosing documents to the public securely (31 July 2025)

Full title: "Disclosing documents to the public securely: hidden personal information and how to avoid an accidental breach". The ICO marks it as under review because of the Data (Use and Access) Act, so check for a newer version.

- Checks should be made on the document before it is disclosed, in proportion to the harm a leak would do.
- Lists methods that do not work: font in the background colour, objects placed over text, text formatted as invisible, hidden rows, columns and worksheets, data moved to remote cells, black rectangles over text in electronic documents.
- Names the places to check in spreadsheets: hidden rows, columns and worksheets, active filters, pivot tables and their cache, links to external workbooks and their cache, embedded information such as data models.
- Warns that Document Inspector in Microsoft Office does not find everything, for example text hidden by its colour.
- Asks for a record of who redacted what, when and why.
- https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/security/disclosing-documents-to-the-public-securely/

### NSA: Redacting with Confidence (Report I333-015R-2005, 13 December 2005)

Full title: "Redacting with Confidence: How to Safely Publish Sanitized Reports Converted From Word to PDF".

- Names three common mistakes: covering text with black, covering or shrinking images, and leaving metadata and document properties in place.
- States the principle this skill tests: sensitive information has to be removed from the document, not just hidden or made illegible.
- https://www.ca7.uscourts.gov/assets/pdf/nsa-redact.pdf

## Enforcement Precedents

### ICO: Police Service of Northern Ireland, GBP 750,000 (3 October 2024)

- A spreadsheet released for a freedom of information request on 8 August 2023 still contained the original worksheet from the HR system. All visible tabs had been deleted, the remaining one was not noticed, and quality assurance did not pick it up.
- It revealed the surnames, initials, ranks and roles of all 9,483 officers and staff.
- Infringements of Articles 5(1)(f), 32(1) and 32(2) UK GDPR. Without the ICO's public sector approach the fine would have been GBP 5.6 million.
- https://ico.org.uk/action-weve-taken/enforcement/2024/10/police-service-of-northern-ireland-mpn/

### ICO: London Borough of Islington, GBP 70,000 (20 August 2013)

- Three workbooks released for a freedom of information request summarised housing data in pivot tables. The pivot tables still held the source rows in hidden sheets.
- 2,375 people who had applied for council housing or were council tenants were affected. The data included ethnic origin and, for some, medical information.
- Monetary penalty under section 55A of the Data Protection Act 1998, for a breach of the seventh data protection principle (security).
- Penalty notice (archived): https://web.archive.org/web/20140213222642/http://ico.org.uk/enforcement/~/media/documents/library/Data_Protection/Notices/islington-council-monetary-penalty-notice.pdf

## Technical Standards

- **ISO/IEC 29500-1** (Office Open XML): .docx and .xlsx are zip archives of XML parts. Hidden sheets, tracked deletions, comments and pivot caches are ordinary parts of the archive.
- **ISO 32000-2:2020** (PDF 2.0): text is stored apart from the shapes drawn over it, redaction annotations mark content for removal but do not remove it, and incremental updates append changes while the earlier content stays in the file.
