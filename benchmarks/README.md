# Score prerecorded OCR text

Run from the repository root with Python 3.11 or newer. The scorer uses the standard library.

~~~
python benchmarks/run.py benchmarks/fixtures/synthetic-gold.jsonl benchmarks/fixtures/synthetic-hypotheses.jsonl
~~~

Supply two UTF-8 JSON Lines files. Each line is a JSON object with a nonblank, stable `document_id`, a one-based integer `page` and a string `text`. Use the **physical** page number, even when the printed page label differs. Choose a document ID shared by both files, such as the source PDF's SHA-256. For example, a line can contain `{"document_id":"sample","page":1,"text":"İnce ışık."}`. Other fields are ignored.

The scorer matches document and page independently of input order. An omitted hypothesis page is counted as deleting the entire reference page and marked `missing`. A record with empty text is distinct from an omitted record. Duplicate keys in either file, unexpected hypothesis pages and an empty reference manifest are input errors. The command writes a JSON report to stdout and exits with status 2 on input errors.

- **CER** counts unit-cost character insertions, deletions and substitutions over Unicode code points, including punctuation and spaces.
- **WER** uses the same edit distance over whitespace-separated tokens, with punctuation kept in its token.
- Both preserve case, including Turkish `I`, `İ`, `ı` and `i`. The default NFC normalization composes equivalent Unicode sequences. Use `--normalization raw` to preserve code points exactly.
- Overall rates divide summed edit counts by summed reference units. A zero denominator gives `null`. The report contains per-page counts and sorted page identities.

Gold should come from an independently reviewed transcript. Before scoring exported OCR text, check that each physical page kept its original slot. Some exports create page identifiers after splitting a document's combined text, so an omitted middle segment can shift the text linked to later pages.

The included Turkish fixture uses intentionally edited text and a missing page to exercise the scorer. Its NFC character and word edit totals are 19 of 93 and 6 of 18. These counts describe the synthetic controls. This contribution covers the scoring step of #2.
