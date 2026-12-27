# ACL 2026 catalogue

`acl2026.json.gz` lists 4,459 papers from ACL 2026 with `id`, `title`, `abstract`, `status` and `venue`: the 2,296 papers of the main conference (2,222 long, 74 short) and the 2,163 papers of Findings of ACL 2026. ReadBack searches it on your computer to find papers similar to yours. Main conference papers can be read for comparison. Findings papers are only listed by title. The file holds no review scores, no rejected papers and no ReadBack results.

- Source: ACL Anthology metadata, <https://aclanthology.org/volumes/2026.acl-long/>, <https://aclanthology.org/volumes/2026.acl-short/> and <https://aclanthology.org/volumes/2026.findings-acl/>, taken from the Anthology's XML (`2026.acl.xml` and `2026.findings.xml`, volume `acl`) at commit `addbef65172d11e1e7eb9eacacb9489a58ee6c59` of <https://github.com/acl-org/acl-anthology> (24 December 2026). `2026.findings.xml` has SHA-256 `367c2e7a767a24d7b3c2a073fd9d32fef4b5f54e77c1f36f952150245f795667`.
- Changes: titles and abstracts were flattened to plain text with whitespace merged. Nothing was reworded. Six papers have no abstract in the source and none here: 2026.acl-long.1232 and five Findings papers.
- Licence: ACL materials from 2016 on, including these titles and abstracts, are © ACL and licensed under the [Creative Commons Attribution 4.0 International License](https://creativecommons.org/licenses/by/4.0/), as stated at <https://aclanthology.org/faq/copyright/>.
- The uncompressed JSON has SHA-256 `e33c3cc1e39e74376d408875e40af2d3874251a60c3df41f19ce4804d6a7cbdb`.

# Word table

`words.json.gz` holds, for 12,456 words, the number of abstracts each occurs in, over 10,799 papers: the 4,459 ACL 2026 papers above and the 6,340 papers of ICML 2026 (PMLR volume 306, position papers left out). It holds counts only: no title, no abstract, no sentence. ReadBack uses it as one set of word weights for every venue, so that a similarity means the same whichever list a paper came from.

- Source of the ICML counts: <https://proceedings.mlr.press/v306/assets/bib/bibliography.bib>, fetched on 27 December 2026, SHA-256 `96c3486e3e18df158ac57ffe40ef9d301e423c22fbf5cf5bcad4705b1273fc33`.
- Words that occur in fewer than three abstracts are left out and count as new words.
- The uncompressed JSON has SHA-256 `145d7057ab771bb419fd2bafda597e5724dd91490e350f9660dacdc8fe72a85b`.

# Other venues

ReadBack ships no titles or abstracts of ICML 2026, IJCAI 2026 or ICLR 2026. When an author names one of these venues, their public proceedings pages are read at that moment and kept only in the author's own work folder. For IJCAI 2026 the main track is read: the sections Main Track, Search and Uncertainty in AI of the proceedings page, 694 titles on 27 December 2026; the special tracks are left out. Only papers that are close enough are ever chosen for comparison, three at most, and sometimes none. A paper is close enough at a similarity of 0.13: the lowest value at which randomly drawn pairs were more often about the same topic than not, and a value that about three in five ACL 2026 or ICML 2026 papers reach with three neighbours in a list of 2,296.
