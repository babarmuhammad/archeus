# Parakeet TDT 0.6B v3 licence check

Card fyq743 (phase A1, V2 research only). Read-only. Anonymous, no cookies, no login, no form, no post. Client User-Agent: `archeus-research/0.1`.

Fetch dates (UTC): 2026-12-06 (this pass, all rows below marked "read 2026-12-06"); 2026-12-03 (earlier pass, kept for comparison). Raw copies are kept in the card scratch folder, not in the repo.

## Bottom line

- The licence for the Parakeet TDT 0.6B v3 weights is still **unresolved**. Two NVIDIA-hosted texts and the Hugging Face metadata disagree. The fetched texts do not settle it.
- Each artifact has its own terms: HF weights (CC-BY-4.0 on HF, NVIDIA Open Model License on the NVIDIA build page), the hosted API on build.nvidia.com (NVIDIA API Trial Terms of Service), and the NIM/NGC container (not readable anonymously, terms not seen).
- Row 13 of `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md` stays correct on the block. Its wording on the build-page Licensing row is now stale (see "What changed since 2026-12-03").

## Sources and what was read

| # | Artifact | URL | Read 2026-12-06 | Result |
|---|---|---|---|---|
| S1 | HF model card, README (YAML + body) | https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3/raw/main/README.md | HTTP 200, 42,888 bytes | `license: cc-by-4.0`; CC-BY-4.0 text |
| S1b | HF model page (rendered) | https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3 | HTTP 200, 645,062 bytes | "License: cc-by-4.0" tag; CC-BY-4.0 in "License/Terms of Use" |
| S2 | NVIDIA build page, model card | https://build.nvidia.com/nvidia/parakeet-tdt-0_6b/modelcard | HTTP 200, 215,352 bytes | Two governing lines, see below. Page states "Current version: `parakeet-tdt-0.6b-v3`" |
| S3 | NVIDIA Open Model License page | https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/ | HTTP 200, 314,553 bytes | "Last Modified: October 24, 2025" |
| S4 | NVIDIA API Trial Terms of Service (PDF) | https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf | HTTP 200, 214,700 bytes, text extracted | Governs the hosted API, not the weights |
| S5 | NGC NIM container page | https://catalog.ngc.nvidia.com/orgs/nim/teams/nvidia/containers/parakeet-tdt-0.6b-v3 | Not readable anonymously: "This resource is unavailable. It may be private - sign in" | Terms not seen. Not logged in (rule: read only) |

An earlier guess at an NGC `teams/nemo/models/parakeet-tdt-0.6b-v3` URL returned 404 and is not a source.

## Verbatim licence text (read 2026-12-06)

S1, HF YAML front matter:
> `license: cc-by-4.0`

S1, HF body, "License/Terms of Use":
> GOVERNING TERMS: Use of this model is governed by the [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/legalcode.en) license.

S1, HF body, earlier:
> Released under a **permissive CC BY 4.0 license**

S2, NVIDIA build page, top block:
> **GOVERNING TERMS:** Use of this **Parakeet-tdt-0.6b-v3** is governed by the NVIDIA open model licence agreement (found at [NVIDIA Open Model License Agreement](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-open-model-license/)).

S2, model card table, "Licensing" row (current page, in the page's data payload):
> GOVERNING TERMS: Use of this model is governed by the [NVIDIA API Trial Terms of Service](https://assets.ngc.nvidia.com/products/api-catalog/legal/NVIDIA%20API%20Trial%20Terms%20of%20Service.pdf).

S2, model card table, "Use Case Restrictions" row:
> Abide by [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/legalcode.en) License

S3, NVIDIA Open Model License, top notice:
> IMPORTANT NOTICE - PLEASE READ AND AGREE BEFORE USING THE NVIDIA MODELS.
> Models are commercially usable.
> You are free to create and distribute Derivative Models.

S3, definition:
> "Model" means the machine learning model, software, checkpoints, learnt weights, algorithms, parameters, configuration files and documentation shared under this Agreement.

S3, grant:
> ... NVIDIA hereby grants to You a perpetual, worldwide, non-exclusive, no-charge, royalty-free, revocable (as stated in Section 2.1) license to publicly perform, publicly display, reproduce, use, create derivative works of, make, have made, sell, offer for sale, distribute (through multiple tiers of distribution) and import the Model.

S3, redistribution condition:
> If you distribute the Model, You must give any other recipients of the Model a copy of this Agreement and include the following attribution notice within a "Notice" text file with such copies: "Licensed by NVIDIA Corporation under the NVIDIA Open Model License";

S3, termination and guardrail conditions (Conditions for Use):
> If You institute copyright or patent litigation ... then any licenses granted to You under this Agreement for that Model or Derivative Model will terminate as of the date such litigation is filed. If You bypass, disable, reduce the efficacy of, or circumvent any technical limitation, safety guardrail ... without a substantially similar Guardrail appropriate for your use case, your rights under this Agreement will automatically terminate.

S3, AI ethics:
> Use of the Models under the Agreement must be consistent with NVIDIA's Trustworthy AI terms

S4, scope of the hosted API (sections 1.2 and 1.4):
> NVIDIA will provide you access to the API Service for limited trial purposes only and without use of the API Service or Generated Content in production.
> Unless you purchase a Subscription from NVIDIA or a Service Provider (as applicable), you may only use the API Service for internal testing and evaluation purposes, not in production.

S4, section 4.2:
> Except as indicated in the Section 1.2 ("Trial Access Rights") above, you may not copy, sell, rent, sublicense, transfer or distribute or make available to others any portion of the API Service or Generated Content.

S4, section 6.3:
> A license accompanying an API Service, such as an AI model license or third-party license, may govern the ownership of Generated Content.

## Which licence governs which artifact

| Artifact | Governing text, as stated by the source | Status |
|---|---|---|
| Weights, HF (`nvidia/parakeet-tdt-0.6b-v3`) | HF metadata and body: CC-BY-4.0 (S1, S1b) | Stated by HF; not mentioned in S2 top block |
| Weights, NVIDIA build page | Top block: NVIDIA Open Model License (S2). Use Case Restrictions row: CC-BY-4.0 (S2) | Conflict inside the page |
| Hosted API, build.nvidia.com | NVIDIA API Trial Terms of Service (S2 Licensing row, S4) | Clear for the hosted API: trial, internal testing and evaluation only, not production |
| NGC / NIM container | Not seen (S5 not readable anonymously) | UNKNOWN |

So the three texts apply to different things. S4 governs the hosted endpoint, not a local copy of the weights. The conflict that matters for Archeus is between S1 (CC-BY-4.0) and S2/S3 (NVIDIA Open Model License) over the weights.

## Do they conflict for our use?

Our use: a local, offline speech-to-text model that is either shipped inside, or downloaded by, a desktop app, plus internal benchmarking.

- **Internal benchmark that ships nothing:** The texts do not bar internal evaluation. S4 allows internal testing and evaluation only when used through the hosted API. A local run does not use S4 at all. Nothing read limits a local internal run to non-commercial use.
- **Shipping or downloading the weights:** Both candidate licences allow redistribution, with conditions. CC-BY-4.0 (S1): attribution. NVIDIA Open Model License (S3): give recipients a copy of the agreement, include the "Notice" file with the exact sentence, keep guardrails, and accept termination on litigation or guardrail removal. The two sets of conditions are different, and both would have to be met if both apply. They are not mutually exclusive, but the NVIDIA text adds obligations CC-BY does not have.
- **Hosted API path:** Not usable for production. Only trial and internal evaluation (S4 sections 1.2, 1.4).

## What each licence requires

| Obligation | CC-BY-4.0 (S1) | NVIDIA Open Model License (S3) | NVIDIA API Trial ToS (S4) |
|---|---|---|---|
| Attribution | Credit and licence link (general knowledge; legalcode not fetched) | "Notice" text file with exact sentence on redistribution | n/a |
| Copy of licence | Not in the fetched text | Required on redistribution | n/a |
| Field of use | Not limited in fetched text ("commercial/non-commercial", S1) | "Models are commercially usable". Special-Purpose Model term exists; this model's status not stated | Trial and internal evaluation only |
| Redistribution | Allowed (S1 wording "permissive") | Allowed with conditions | Not allowed (section 4.2) |
| Termination | Not in fetched text | Litigation and guardrail-removal triggers (S3) | Subscription and credit terms (S4) |
| Trademark | Not in fetched text | No NVIDIA trade names beyond origin and Notice file (S3) | n/a |

## What changed since 2026-12-03

1. The S2 "Licensing" row now names the NVIDIA API Trial Terms of Service. The 2026-12-03 note recorded that row as CC-BY-4.0. The S2 "Use Case Restrictions" row still says CC-BY-4.0. The 2026-12-03 quote came from a row that now reads differently; the page or its data payload changed between the two fetches, or the earlier extraction read a different field. Not determined which.
2. Row 13 of the architecture document says the build card's "Licensing row" names CC-BY-4.0. That is now only true of "Use Case Restrictions". Its wording needs a sharper row text (suggested below).
3. The NGC container page was not readable anonymously; the 2026-12-03 note did not check it.

## Open points (for the owner and counsel)

1. Which licence governs the weights: CC-BY-4.0 (HF) or the NVIDIA Open Model License (build page top block). Not settled by any fetched text. Legal question.
2. Whether the NVIDIA page is the right licence document for this model version (S3 is versioned only by "Last Modified: October 24, 2025"; the model version is not tied to the licence in the fetched text).
3. The NGC/NIM container terms: not seen. Needed only if a container or NIM is considered.
4. Whether the S4 trial terms apply to any benchmark run through build.nvidia.com (internal testing and evaluation: yes, by the text). Not a shipping path.
5. The CC-BY-4.0 legalcode page was not fetched in either pass; its obligations are stated from general knowledge.
6. Whether "Models are commercially usable" (S3) is binding or a plain-language summary. Not determined from the page.
7. The pages are single fetches; later changes to the HF card, the build card or the NGC page were not checked beyond today's fetch.

## Recommendation (one, for the owner)

Keep Parakeet TDT v3 blocked as a PV-1 gate input, PV-2 engine choice, NOTICE text and bundled weight, as row 13 and V2:78 already do. Ask counsel to read the two licence texts against this model (questions in "Open points" 1 to 3) and to confirm which one governs the weights before any Parakeet result is used. V2:78 asks for "a person with authority" to settle the conflict; the owner names that person (r67: this sentence added, the earlier text named counsel only; PV-1 plan PV1-Q14 gives the same rule). Until then, a local internal benchmark may run only if it ships nothing and its result is not used for any gate.

This is a research finding, not legal advice. A lawyer would need to confirm: which licence governs the weights; whether both licences' conditions apply at once; what the Notice-file and copy-of-licence duties mean for a desktop installer; whether the guardrail and litigation termination clauses are acceptable; and the status of the NGC container terms.

## Suggested row 13 wording (not applied: the architecture document is out of scope for this card)

"Parakeet TDT v3 weights: HF metadata CC-BY-4.0 vs NVIDIA Open Model License (build page top block, read 2026-12-06); build page Use Case Restrictions row CC-BY-4.0; build page Licensing row now names NVIDIA API Trial Terms (hosted API, trial only); NGC container terms not readable anonymously. Unresolved, needs counsel. Blocks gate, engine choice, NOTICE and bundling per V2:78."
