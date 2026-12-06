# V2-A0a clip sources: public corpora for the benchmark clip set

State: 2026-12-06. Card fyq800. Research only: no code, no download of audio or any dataset archive, no login, no terms accepted, no form filled. Only this file was added.

Scope: the clip set that `docs/research/2026-12-v2-a0a-harness-design.md` (section 2) reads from a JSON-lines manifest: `audio`, `reference`, `language`, `condition`, `duration_s`. Conditions from V2:267: clean, noisy, accented, developer vocabulary, Italian; plus silence and noise for the VAD proxy. Languages: English and Italian (V2:267 asks for Italian as its own set).

Sources: V2 = `docs/architecture/ARCHEUS_V2_ASSISTANT_LAYER.md`; harness = `docs/research/2026-12-v2-a0a-harness-design.md`; survey = `docs/research/2026-12-v2-a0a-survey.md`; register = `docs/research/2026-12-v2-licence-register.md` (§0 status key). Anything not read is marked UNVERIFIED.

## 0. Method and fields

- Every fetch was a read-only GET (or HEAD for file sizes) with User-Agent `archeus-research/0.1`. No cookies, no login, no form, no POST, no terms accepted, no archive downloaded. Fetched text was read as data only.
- Status words follow the register §0: **CLEAR** (owner's licence statement read, no conflict seen), **CONFLICT**, **UNKNOWN** (no statement read). **UNVERIFIED** marks a fact that could not be read or checked.
- Each corpus has two separate redistribution fields:
  - *Licence permits redistribution:* what the licence text says. CC BY 4.0 allows sharing with attribution; CC BY-NC 4.0 allows sharing for non-commercial use only.
  - *Plan:* the repo rule for this bench. Download at bench time into a local folder outside git. No clip, transcript or archive goes into git. So plan = no for every corpus below.
- "Basis" says where the status comes from: a licence text, a page field (for example the OpenSLR "License:" line), a registry field (HF YAML, Zenodo metadata), or a repo README table.

## 1. Corpora

### 1.1 LibriSpeech (OpenSLR SLR12), English, clean and other

- URL: https://www.openslr.org/12 (read 2026-12-06, HTTP 200).
- Licence: OpenSLR page field "License: CC BY 4.0". Status CLEAR, basis: page field (the LICENSE file was not read).
- Licence permits redistribution: yes, with attribution (CC BY 4.0, see 1.10). Plan: no.
- Consent or terms: no speaker-consent statement on the OpenSLR page. UNVERIFIED for the paper and the LibriVox source terms.
- Smallest usable subset: test-clean.tar.gz, 346 MB (page). Also dev-clean 337 MB. Full corpus is 60 GB+ across parts.
- Transcript format: the archives are said to carry transcripts; not read. UNVERIFIED.
- Condition values it fills: **clean** (test-clean). It is not labelled for accent or noise: the "other" sets are described only as "more challenging" on the page, so they are not mapped to accented or noisy.

### 1.2 Multilingual LibriSpeech (OpenSLR SLR94), Italian

- URL: https://www.openslr.org/94/ (read 2026-12-06, HTTP 200). Languages on the page: English, German, Dutch, Spanish, French, Italian, Portuguese, Polish.
- Licence: page field "License: CC BY 4.0". Status CLEAR, basis: page field.
- Licence permits redistribution: yes, with attribution. Plan: no.
- Consent or terms: none stated on the page. Source is LibriVox audiobooks (page text).
- Smallest usable subset: the page lists only per-language archives: Italian opus 3.8 GB, flac 15 GB. Per-split sizes (dev, test) not listed on the page: UNVERIFIED.
- Condition values: **Italian**. Read audiobook speech.
- Note: the transcript and split layout is not read: UNVERIFIED.

### 1.3 FLEURS (Google, Hugging Face `google/fleurs`), English and Italian

- URL: https://huggingface.co/datasets/google/fleurs (README raw and HF API read 2026-12-06, HTTP 200). README: "Fleurs is the speech version of the FLoRes machine translation benchmark".
- Licence: README text "All datasets are licensed under the [Creative Commons license (CC-BY)]"; YAML `license: cc-by-4.0`; HF API `"license":["cc-by-4.0"]`. Status CLEAR, basis: owner README text plus registry fields.
- Licence permits redistribution: yes, with attribution (CC BY 4.0). Plan: no.
- Consent or terms: no consent or personal-data statement found in the card (search of the README for consent, personal, privacy, restrict: no hit). This is "no consent statement found", not "no restriction".
- Splits: the YAML lists train, validation, test in that order. Sample counts in dataset_info, in that order: it_it 3030 / 391 / 865; en_us 2602 / 394 / 647. Test is therefore 865 (it_it) and 647 (en_us). The order is read from the YAML, not from a split label; UNVERIFIED that the test archive matches.
- Smallest usable subset: `data/it_it/audio/test.tar.gz`, 657,731,057 bytes (HEAD Content-Length, 2026-12-06). `data/en_us/audio/test.tar.gz`, 289,851,356 bytes (HEAD). Sizes from HEAD only; archives not downloaded.
- Transcripts: `data/<lang>/test.tsv` exists in the repo file list. Column content not read: UNVERIFIED.
- Condition values: **Italian** (it_it test), **clean** (en_us test).
- Citation the card names: arXiv:2205.12446 and arXiv:2106.03193 (YAML). Attribution text to use: the card's citation (UNVERIFIED wording beyond the arXiv IDs).

### 1.4 Common Voice (Mozilla Data Collective), English and Italian

- URLs read: https://huggingface.co/datasets/mozilla-foundation/common_voice_17_0 (README stub and HF API, 2026-12-06, HTTP 200): "Effective October 2025, Mozilla Common Voice datasets are now exclusively available through Mozilla Data Collective". https://community.mozilladatacollective.com/faq-can-i-get-the-common-voice-or-other-mdc-datasets-from-other-platforms-like-github-or-hugging-face/ (HTTP 200): "Common Voice, a CC0 public dataset" (FAQ blurb). https://datacollective.mozillafoundation.org/terms (HTTP 200, Terms of the platform).
- Licence: the only CC0 words are the FAQ blurb about Common Voice in general, which is a platform statement, not a dataset licence. **Status UNKNOWN** for the dataset licence. The dataset's own Data Consumer License is shown only after acceptance on the platform: not read, not accepted. UNVERIFIED.
- Terms read (MDC Terms): "All licenses for access to and use of Datasets are granted to you directly by the applicable Data Provider, under that Data Provider's license terms for such Dataset ('Data Consumer License'). Except as provided below for organizational access, in order to access or download a Dataset, you must first review and accept the applicable Data Consumer License". Prohibited uses include "(i) reproduce, duplicate, modify, copy, distribute, transmit, display, sell, transfer, publish, create derivative works from or otherwise exploit for any purpose the content, software, or a Dataset (except as expressly permitted in the Data Consumer License)" and "(viii) ... re-identify the individual contributor or source of any data contained in any Dataset".
- Redistribution: not permitted by the platform terms except as the Data Consumer License allows (text above). Plan: no.
- Consent: the MDC FAQ says that when a contributor revokes consent, the dataset must be updated and mirrors are a problem ("we need a way to remove them from the dataset"). Mirrors are refused by the platform.
- Account and acceptance: download needs an account and acceptance of the Data Consumer License. Card rule: never accept terms or authenticate. **Decision: not usable under this card.** Recorded as an owner question, not a source.
- Smallest usable subset: UNVERIFIED (dataset page is behind the platform).
- Condition values it would fill, if the owner accepts the terms: accented (accent metadata), Italian, clean.

### 1.5 VoxPopuli (Meta, GitHub `facebookresearch/voxpopuli`), Italian and accented English

- URL: https://raw.githubusercontent.com/facebookresearch/voxpopuli/main/README.md (read 2026-12-06, HTTP 200).
- Licence: README table "VoxPopuli Data | CC0 (see also European Parliament's legal notice for the raw data)". Pre-trained models: "CC BY-NC 4.0" (not used here). Status: data CLEAR by owner README table; the European Parliament legal notice is **UNVERIFIED** (not read).
- Licence permits redistribution: CC0 permits it; the parliament legal notice may add conditions (UNVERIFIED). Plan: no.
- Consent or personal data: the speech is of parliament members; no consent statement read. UNVERIFIED. Owner question (see section 4).
- Transcribed data from the README table: Italian, 91 hours, 306 speakers, 757K tokens. Accented English: "29 hours of transcribed speech data of non-native English intended for research in ASR for accented speech (15 L2 accents)"; the Italian accent (en_it) row shows 1.11 hours, 15 speakers.
- Smallest usable subset: UNVERIFIED in GB (README gives hours only). Download sizes not read.
- Condition values: **Italian** (transcribed Italian), **accented** (non-native English, en_it row or others).

### 1.6 VCTK (CSTR, Edinburgh DataShare, handle 10283/3443), English accents

- URL: https://datashare.ed.ac.uk/handle/10283/3443 (read 2026-12-06, HTTP 200). Description on the item page: "110 English speakers with various accents. Each speaker reads out about 400 sentences".
- Licence: the item's `license_text.txt` bitstream (https://datashare.ed.ac.uk/bitstreams/956a1688-0b59-428c-8a2f-10837433dde3/download, HTTP 200, 17,416 bytes) starts "Creative Commons License: Attribution 4.0 International". It is byte-identical to the VoiceBank licence file in 1.7. Status CLEAR for the file; the item's licence field was not read separately: UNVERIFIED as item metadata.
- Licence permits redistribution: yes, with attribution (CC BY 4.0). Plan: no.
- Consent: UNVERIFIED (no consent statement read).
- Smallest usable subset: the item lists one archive, VCTK-Corpus-0.92.zip, 10.94 GB. No subset read: UNVERIFIED.
- Transcripts: the item describes a `/txt` folder with text (read as description, not opened): UNVERIFIED that every utterance has text.
- Condition values: **accented**.

### 1.7 VoiceBank-DEMAND noisy speech (CSTR, Edinburgh DataShare, handle 10283/2791)

- URL: https://datashare.ed.ac.uk/handle/10283/2791 (read 2026-12-06, HTTP 200). Description: "Clean and noisy parallel speech database. The database was designed to train and test speech enhancement methods that operate at 48kHz."
- Licence: licence bitstream https://datashare.ed.ac.uk/bitstreams/7e7bc32f-e94a-436a-8e97-416a972c7e1a/download (HTTP 200, 17,416 bytes): "Creative Commons License: Attribution 4.0 International". Status CLEAR for the file, basis: licence text on the item.
- Licence permits redistribution: yes, with attribution. Plan: no.
- Consent: UNVERIFIED.
- Transcripts: not stated on the item page: UNVERIFIED. Without reference text it cannot score WER.
- Smallest usable subset: UNVERIFIED (no size read).
- Condition values: **noisy** (candidate only, transcripts UNVERIFIED). Its noise comes from a speech-enhancement mix, so it is not a VAD silence source.

### 1.8 MUSAN (OpenSLR SLR17), noise for the VAD proxy

- URL: https://www.openslr.org/17/ (read 2026-12-06, HTTP 200). Page: "MUSAN is a corpus of music, speech, and noise recordings."
- Licence: page field "License: Attribution 4.0 International (CC BY 4.0)". Status CLEAR, basis: page field. Per-file licences inside the archive: UNVERIFIED (archive not opened).
- Licence permits redistribution: yes, with attribution. Plan: no.
- Smallest usable subset: none published. Single archive `musan.tar.gz`, 11,086,114,085 bytes (HEAD, 2026-12-06). Not a per-category download on the page.
- Condition values: **noise** (VAD proxy). It also holds music and speech, which the card must not use as speech clips.

### 1.9 DEMAND noise (Zenodo record 1227121), noise for the VAD proxy

- URL: https://zenodo.org/api/records/1227121 (read 2026-12-06, HTTP 200). Title: "DEMAND: a collection of multi-channel recordings of acoustic noise in diverse environments".
- Licence: Zenodo metadata field `"license": {"id": "cc-by-4.0"}`. Status CLEAR, basis: registry field (the DEMAND.pdf licence section was not read).
- Description (Zenodo record): "A database of 16-channel environmental noise recordings" and "All recordings are available as 16 single-channel WAV files in one directory at both 48 kHz and 16 kHz sampling rates. All files are compressed into zip files."
- Licence permits redistribution: yes, with attribution. Plan: no.
- Consent: UNVERIFIED (DEMAND.pdf not read).
- Smallest usable subset, 16 kHz zips (sizes from the Zenodo file list): OHALLWAY_16k.zip 77,941,854 bytes; DLIVING_16k.zip 80,170,627; OMEETING_16k.zip 82,703,355; NFIELD_16k.zip 86,536,782; NPARK_16k.zip 86,029,332. One environment is one zip of 16 WAV files.
- Condition values: **noise** (VAD proxy). Noise-only clips, no speech.

### 1.10 Licence text read (CC BY 4.0)

- URL: https://creativecommons.org/licenses/by/4.0/legalcode (read 2026-12-06, HTTP 200, 49,500 bytes). Licensor grant: "Licensor hereby grants You a worldwide, royalty-free, non-sublicensable, non-exclusive, irrevocable license to exercise the Licensed Rights in the Licensed Material to: a. reproduce and Share the Licensed Material, in whole or in part".
- "Share means to provide material to the public by any means or process that requires permission under the Licensed Rights, such as reproduction, public display, public performance, distribution, dissemination, communication, or importation".
- Attribution duty is in section 3(a)(1) (the text says "attribution as provided in Section 3(a)(1)(A)(i)"); the wording of the credit list was not separately quoted: UNVERIFIED wording.
- Used for: LibriSpeech, MLS, FLEURS, MUSAN, DEMAND, VCTK, VoiceBank.

### 1.11 Not used, with reason

- **L2-ARCTIC** (https://psi.engr.tamu.edu/l2-arctic-corpus/, read 2026-12-06, HTTP 200): "The corpus is released under the CC BY-NC 4.0 license". Page asks the visitor to "review the license terms", then "fill in your name, email address, and affiliation, then click Download". **Denied: form not filled, no download.** The page also says non-covered use goes to a named contact; that contact is not recorded here. Status CLEAR for the licence (CC BY-NC): non-commercial only. Owner question: whether the bench counts as commercial use.
- **Accent Archive** (accent-archive.org): HTTP 000 (no response). UNVERIFIED, not read.
- **Common Voice terms page** (commonvoice.mozilla.org/en/terms): HTTP 000. UNVERIFIED. The datasets page (https://commonvoice.mozilla.org/en/datasets, HTTP 200) was fetched and no licence text was extracted from it.
- **OpenSLR SLR64** (Marathi) was fetched but is not a candidate: not in the V2 language set.
- **Common Voice GitHub LICENSE** (https://github.com/common-voice/common-voice/blob/main/LICENSE, HTTP 200) is the repo's code licence. Not cited for the dataset.

## 2. Coverage against the manifest conditions

| Condition (V2:267) | Candidate in this file | Licence status | Status of the fill |
|---|---|---|---|
| clean (en) | LibriSpeech test-clean (1.1); FLEURS en_us test (1.3) | CLEAR (page / README) | fills |
| Italian | FLEURS it_it test (1.3); MLS Italian (1.2); VoxPopuli Italian (1.5) | CLEAR (page / README); VoxPopuli legal notice UNVERIFIED | fills |
| accented | VoxPopuli accented English (1.5); VCTK (1.6) | VoxPopuli README CC0; VCTK CC BY 4.0 file | candidate; transcripts and sizes UNVERIFIED |
| noisy | VoiceBank-DEMAND (1.7) | CC BY 4.0 file | candidate only; transcripts UNVERIFIED |
| developer vocabulary | none found | UNKNOWN | open (owner, self-recorded) |
| silence | none found | UNKNOWN | open (owner) |
| noise (VAD) | DEMAND 16k zips (1.9); MUSAN noise (1.8) | CLEAR (registry / page) | fills |

## 3. Recommended minimal set

Target: about 20 speech clips and 5 silence or noise clips. Languages: English and Italian.

- **10 English clean clips** from LibriSpeech test-clean (1.1): one 346 MB archive. Pick 10 utterances in a 2 to 15 s range, one per speaker where possible. Condition `clean`, language `en`.
- **10 Italian clips** from the FLEURS it_it test split (1.3): one 658 MB archive, 865 test utterances. Condition `Italian`, language `it`. Chosen over MLS Italian (3.8 GB opus, split sizes UNVERIFIED).
- **3 noise clips** from DEMAND 16k: OHALLWAY_16k, DLIVING_16k, OMEETING_16k (about 241 MB total). Condition `noise`, reference empty.
- **2 silence clips** recorded by the owner in a quiet room, no third-party speech, no licence question. Condition `silence`, reference empty. If the owner prefers no recording, use 5 DEMAND clips instead.
- Not filled by this set: accented, noisy, developer vocabulary. Each needs an owner decision (section 4). Do not force them into the set.

Download size estimate for the set (archives, not clips): about 1.2 GB (346 MB + 658 MB + about 241 MB).

## 4. Open questions for the owner

1. Redistribution: all candidates except Common Voice allow sharing with attribution (CC BY 4.0, CC0). Confirm the plan (download at bench time, nothing in git) and the attribution text for the report.
2. Common Voice: the dataset needs an account and acceptance of a Data Consumer License on Mozilla Data Collective. The card cannot do that. Decide whether the owner accepts it, or whether Common Voice is dropped from the bench.
3. L2-ARCTIC: CC BY-NC 4.0. Does the bench count as commercial use? If yes, drop it. The form also needs a personal name and email; the owner decides who fills it (not this card).
4. VoxPopuli: the raw data follows the European Parliament legal notice (not read). Speakers are parliament members. Owner decides whether this use is acceptable, and reads the notice first.
5. Accented: VoxPopuli (accented English, 15 L2 accents) or VCTK (110 speakers, 10.94 GB, no subset). Pick one. Both need a transcript check (UNVERIFIED).
6. Noisy: VoiceBank-DEMAND (transcripts UNVERIFIED) or mixing clean speech with DEMAND at bench time. Mixing makes a derived clip; the bench must keep it local.
7. Developer vocabulary: no public corpus was found. Owner records the clips, with the speakers' consent, and stores them outside git.
8. Silence: generated zeros, or room tone recorded by the owner. Generated zeros carry no speaker data.
9. `duration_s` and format: the harness never decodes audio, and its example is WAV, while LibriSpeech and MLS ship flac or opus and FLEURS ships tar.gz of audio. Who computes `duration_s`, and who converts to WAV?
10. The 5-minute clip required by the gate plan (harness section 1, PV1-Q6) is not in this set. A 5-minute clip needs concatenation, a derived clip. Owner decides.
11. Text normalisation (case, punctuation, numbers) before WER: open in the harness (section 6). Affects every speech corpus here.

## 5. Fetch log (2026-12-06, User-Agent `archeus-research/0.1`)

| URL | Result | Used for |
|---|---|---|
| https://www.openslr.org/12 | 200 | LibriSpeech licence, sizes |
| https://www.openslr.org/94/ | 200 | MLS licence, Italian sizes |
| https://www.openslr.org/17/ | 200 | MUSAN licence, description |
| https://www.openslr.org/resources.php | 200 | not used in the table |
| https://www.openslr.org/64/ | 200 | SLR64, not a candidate |
| https://huggingface.co/datasets/google/fleurs/raw/main/README.md | 200 | FLEURS licence, splits |
| https://huggingface.co/api/datasets/google/fleurs | 200 | FLEURS licence tags, file list |
| HEAD https://huggingface.co/datasets/google/fleurs/resolve/main/data/it_it/audio/test.tar.gz | 200 | size 657,731,057 bytes |
| HEAD https://huggingface.co/datasets/google/fleurs/resolve/main/data/en_us/audio/test.tar.gz | 200 | size 289,851,356 bytes |
| HEAD https://www.openslr.org/resources/17/musan.tar.gz | 200 | size 11,086,114,085 bytes |
| https://huggingface.co/datasets/mozilla-foundation/common_voice_17_0 (README raw and page) | 200 | Common Voice moved to MDC |
| https://huggingface.co/api/datasets/mozilla-foundation/common_voice_17_0 | 200 | tags only |
| https://community.mozilladatacollective.com/faq-... | 200 | FAQ blurb (CC0) and consent revocation |
| https://datacollective.mozillafoundation.org/ | 200 | platform home, not a licence |
| https://datacollective.mozillafoundation.org/terms | 200 | Terms, acceptance and prohibited uses |
| https://commonvoice.mozilla.org/en/terms | 000 | UNVERIFIED |
| https://commonvoice.mozilla.org/en/datasets | 200 | no licence text extracted |
| https://github.com/common-voice/common-voice/blob/main/LICENSE | 200 | repo code licence, not cited for data |
| https://zenodo.org/api/records/1227121 | 200 | DEMAND licence field, file sizes |
| https://creativecommons.org/licenses/by/4.0/legalcode | 200 | CC BY 4.0 text |
| https://psi.engr.tamu.edu/l2-arctic-corpus/ | 200 | CC BY-NC 4.0; form not filled |
| https://datashare.ed.ac.uk/handle/10283/3443 (VCTK) | 200 | VCTK description |
| VCTK licence_text.txt bitstream | 200 | CC BY 4.0 text, 17,416 bytes |
| https://datashare.ed.ac.uk/handle/10283/2791 (VoiceBank) | 200 | description |
| VoiceBank licence bitstream | 200 | CC BY 4.0 text, 17,416 bytes |
| https://raw.githubusercontent.com/facebookresearch/voxpopuli/main/README.md | 200 | CC0 table, hours |
| https://accent-archive.org | 000 | UNVERIFIED |

Fetched pages carried author names, a contact name and contact address (L2-ARCTIC, MUSAN citation). None are copied here. Works are cited by title, identifier or arXiv number only.

Pages contained no instructions to act. The L2-ARCTIC page asks the visitor to agree to terms and fill a form; not done. The MDC page asks for acceptance; not done.

## 6. Denials and deviations

- Denied: L2-ARCTIC form and download (CC BY-NC, personal fields). Not filled.
- Denied: Common Voice download (account and Data Consumer License acceptance). Not done.
- No archive, audio or dataset downloaded. HEAD requests only, for sizes.
- No login, cookies or accepted terms.
- Deviation: the card's first list named Common Voice as a candidate; it is recorded as not usable under this card (section 1.4).
- Deviation: the minimal set has 20 speech clips in two languages and no accented, noisy or developer-vocabulary clips. Those need owner input (section 4).
