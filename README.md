# Collection of data journal characteristics (ISSN, Journal title, Publisher, URL, and Data Journal type)

🌐 **Live Registry:** [https://harrytyp.github.io/data-journals/](https://harrytyp.github.io/data-journals/)

The collection is based on a collection of data journal characteristics within research in the project re3data COREF. This initial dataset has been published together with a comprehensive data documentation: Kindling & Strecker (2022) List of data journals. Zenodo. DOI: https://doi.org/10.5281/zenodo.7082126.  

The collection is shared to be supplemented and continued by the community.

> **📖 See [CONTRIBUTING.md](CONTRIBUTING.md) for scope, inclusion criteria, and how to add journals.**

## Characteristics

ISSN: ISSN of the data journal (manually added)

journal_title: title of the data journal (retrieved from Crossref on 2022-10-11 for the initial dataset)

publisher: Publisher of the data journal (retrieved from Crossref on 2022-10-11 and harmonized for the initial dataset)

URL: URL of the journal homepage (manually added)

data_journal_type: Type of the data journal (manually added); either pure (journal has a strong focus on publishing data papers) or mixed (journal also publishes other publication types)

## Sources
A list of publications on data journals is curated in Zotero: https://www.zotero.org/groups/2316312/oabb/collections/MVSCZTBL

## License and data sources

- **Registry data and site code:** CC0 1.0 Universal (see [license](license)).
- **Initial dataset:** Kindling & Strecker (2022), *List of data journals*, Zenodo, CC0 1.0 — https://doi.org/10.5281/zenodo.7082126 (same CC0 waiver; cited on the site).
- **Discovery metadata:** OpenAlex (CC0 1.0) — phrase counts and source metadata for candidates.
- **Evidence quotes:** short excerpts from journal author guidelines, cited with source URL in `data/candidate_review.json`.
- **Fonts:** Inter and JetBrains Mono, SIL Open Font License 1.1 (loaded via Google Fonts).
- **Tooling:** `requests` (Apache-2.0) only as a Python dependency; GitHub Actions for automation.
