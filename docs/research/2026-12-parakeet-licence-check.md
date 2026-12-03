# Parakeet TDT 0.6B v3 licence check

Fetch date: 2026-12-03 (UTC). Client User-Agent: `archeus-research/0.1`. Anonymous, no cookies, no login, no posting. Raw copies kept in this folder: `hf_readme.md`, `nvidia_build_modelcard.html`, `nvidia_open_model_license.html`.

## Sources

1. Hugging Face model card (README with YAML front matter). Fetched: https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3/raw/main/README.md. HTTP 200, 42,888 bytes.
2. NVIDIA build.nvidia.com model card (same model, slug `parakeet-tdt-0_6b`). Fetched: https://build.nvidia.com/nvidia/parakeet-tdt-0_6b/modelcard. HTTP 200, 215,351 bytes. The page states "Current version: `parakeet-tdt-0.6b-v3`", so it is the v3 card.
3. Extra: the licence page that the NVIDIA card links to. Fetched: https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/. HTTP 200. Not requested, added to check the licence the NVIDIA card names.

## Verbatim licence text

Source 1, Hugging Face YAML front matter (line 2):
> `license: cc-by-4.0`

Source 1, Hugging Face body, "License/Terms of Use" section:
> GOVERNING TERMS: Use of this model is governed by the [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/legalcode.en) license.

Source 1, Hugging Face body, earlier lines:
> This model is ready for commercial/non-commercial use.
> * Released under a **permissive CC BY 4.0 license**

Source 1, Hugging Face model card table, "Licensing" row:
> GOVERNING TERMS: Use of this model is governed by the [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/legalcode.en) license.

Source 2, NVIDIA build page, top "GOVERNING TERMS" block (after the language list):
> **GOVERNING TERMS:** Use of this **Parakeet-tdt-0.6b-v3** is governed by the NVIDIA open model licence agreement (found at [NVIDIA Open Model License Agreement](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/)).

Source 2, NVIDIA build page, model card "Licensing" row:
> Licensing | GOVERNING TERMS: Use of this model is governed by the [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/legalcode.en) license.

Source 2, NVIDIA build page, "Use Case Restrictions" row:
> Use Case Restrictions | Abide by [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/legalcode.en) License

Source 3, NVIDIA Open Model License page, distribution clause (excerpt):
> If you distribute the Model, You must give any other recipients of the Model a copy of this Agreement and include the following attribution notice within a "Notice" text file with such copies: "Licensed by NVIDIA Corporation under the NVIDIA Open Model License";

Source 3, same page, commercial-use line (excerpt, context not confirmed, see UNVERIFIED):
> Models are commercially usable.

## Agreement or conflict

**Conflict, inside NVIDIA's own page.** The two sources do not agree:

- Hugging Face card: CC-BY-4.0 everywhere (YAML, body, table). No mention of the NVIDIA Open Model License.
- NVIDIA build card: the top "GOVERNING TERMS" block names the **NVIDIA Open Model License Agreement**, but the "Licensing" row and "Use Case Restrictions" row name **CC-BY-4.0**. The page gives two governing licences for one model.

The NVIDIA page also contains no "evaluation-only" or "non-commercial-only" term. The only "non-commercial" wording is on the Hugging Face card ("ready for commercial/non-commercial use"), which is not a restriction.

Which licence governs cannot be settled from these pages. A legal reading is needed. This check does not give that reading.

## What it means for a benchmark run versus shipping

Stated only as what the texts say, not as legal advice.

- **Benchmark run (internal evaluation):** Neither text, as fetched, bars running the model for internal evaluation. Both name a licence that allows use. Nothing in the fetched text limits the run to non-commercial use.
- **Shipping (product or service that includes the weights):** Under CC-BY-4.0 (the Hugging Face and table terms), redistribution and commercial use are allowed with attribution. CC-BY-4.0 terms are general knowledge, not checked against the legalcode page (not fetched). Under the NVIDIA Open Model License (the top NVIDIA block and the linked page), the fetched text says the models are commercially usable and that distribution requires a copy of the agreement plus the attribution text "Licensed by NVIDIA Corporation under the NVIDIA Open Model License" in a "Notice" file. It also has conditions on guardrails and litigation termination, which were not analysed here.
- **Attribution / NOTICE:** Both paths appear to require attribution. CC-BY-4.0 requires credit and a licence link. The NVIDIA Open Model License requires a "Notice" file with the exact phrase above. If shipping, plan for both, pending a legal read.
- **Weights redistribution:** Not restricted by either fetched text, but the NVIDIA licence adds the copy-of-agreement and Notice requirements above.
- **Trademark:** The NVIDIA licence grants no use of NVIDIA trade names beyond describing origin and reproducing the Notice file.

Recommended action for the project (not legal advice): treat the licence as UNRESOLVED for any gate or shipping decision until a person with authority confirms which NVIDIA licence applies. Stricter reading used here: a local internal benchmark may run only if it ships nothing (no weights or model files in any build or installer, no NOTICE text), and its result is not used to pass the PV-1 gate or to choose the PV-2 engine. Bundling, NOTICE text, the PV-1 gate and the PV-2 engine choice wait for that decision.

## UNVERIFIED items

1. Which licence governs. The two NVIDIA-hosted sources conflict. Not resolved here.
2. The CC-BY-4.0 legalcode page (https://creativecommons.org/licenses/by/4.0/legalcode.en) was not fetched. Its obligations are stated from general knowledge.
3. The NVIDIA Open Model License page: the line "Models are commercially usable." (line 1875 of the extracted text) sits near the top of the agreement. Not confirmed whether it is a binding term or a plain-language summary. The Notice clause and the guardrail and termination clauses were read from the same page but not checked against any executed or versioned copy.
4. Whether the NVIDIA Open Model License version on that page is the one meant for this model. Not confirmed; the page is not versioned in the fetched text.
5. The HF YAML `license: cc-by-4.0` field is the metadata Hugging Face uses for filtering. Its legal weight is not established.
6. The NVIDIA build page is a single fetch. Its content may differ from the live page at other times; no cache check was made.
7. The Hugging Face README was fetched from the `raw/main` path. Any later commit to the card was not checked.
