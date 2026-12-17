# Batch 3 sample walkthrough

The running app used the fictional sample catalogue and the local keyword index on this laptop. The same profile was used in each interface language. A college student in Gujarat asked for help with fees and confirmed tuition as the expense. The request was `  मुझे कॉलेज की फ़ीस भरने में मदद चाहिए  `, including the leading and trailing spaces and the original nukta spelling.

| Interface | Checks in Chrome | Viewport |
| --- | --- | --- |
| English | Welcome, initial expense question, Not sure, Back, tuition and Gujarat selections, shortlist, checklist, simulated search error and retry, no-match guidance | 390 px |
| हिन्दी | Welcome, initial expense question, पता नहीं, पीछे, tuition and Gujarat selections, shortlist, checklist, simulated search error and retry, no-match guidance | 320 px |
| Hinglish | Welcome, initial expense question, Pata nahi, Peechhe, tuition and Gujarat selections, shortlist, checklist, simulated search error and retry, no-match guidance | 320 px |

- The first question used `expense_type`. Back reopened the same question and showed the earlier `unsure` selection. Choosing `tuition` led to `TEST-Q-STATE`. The Hindi-to-English switch preserved that question ID and `expense_type=tuition`. Reopening the expense question in English confirmed that `tuition` was still selected.
- All three walkthroughs returned `TEST-001` and `TEST-004` in that order. Switching among the three languages kept both scheme IDs, the open checklist, and the checked box in `TEST-001`. Language changes sent zero search requests.
- The original catalogue `official_name` field for `TEST-001` stayed verbatim across the switch, including in Hindi. It is an English name from a fictional record and the app identified it as sample wording. App guidance has its own label. Actual official programme wording awaits the team data.
- Chrome sent the original Hindi query, including surrounding spaces. Browser-driven composition with `Input.imeSetComposition` verified that Enter during composition sent zero search requests and that committed `फ़ीस` remained in the input. Chrome also inserted a line break during the simulated Enter. A physical Hindi keyboard or operating-system IME was outside this check.
- A long Hindi question and option with a repeated unbroken Devanagari sequence wrapped without horizontal overflow at 320 px. The three normal walkthroughs also passed the horizontal overflow check.
- With `hi.json` absent and then with `hi-Latn.json` absent, the running app showed the built-in English welcome and search controls and could submit a request. Backend question translations were still available. Both files were restored.
- Backend tests passed (161), frontend tests passed (5), the production build passed, and the v1 runtime contract validator passed. The backend tests cover bare `फीस`, decomposed `फ़ीस`, precomposed `फ़ीस`, `fees`, `fee`, full-width `ＦＥＥＳ`, and mixed Hindi and English. The request parser preserves the original string and the local matcher normalizes its own copy.
- The existing local index was unavailable on the first start. A sample-only rebuild and restart restored search readiness before the walkthrough.

## Missing translations

- The English, Hindi and Hinglish interface catalogues have the same string IDs and named placeholders.
- The fixture question bank provides all three labels for the questions and choices in the walkthrough. The original scheme name, summary, benefit wording, individual document names and evidence excerpts have no reviewed interface-language translations. Their catalogue wording is shown as supplied.
- Detailed evaluator explanations for conditions, overall evaluation, application availability and document readiness are English app guidance. Their Hindi and Hinglish versions are pending. The displayed status labels for decisions, conditions, windows and checklist controls are available in all three languages.

## Fluent-reader review

- Review the Hindi and Hinglish welcome, input placeholder, privacy and retry guidance, and no-match text in the locale catalogues.
- Review the expense question and `tuition`, `living`, `both`, `unsure` and `view_results` labels, alongside the domicile and income prompts. Question wording lives in the v1 question bank. The two fixed controls and typed-reply guidance live in the backend guided search code.
- Review the distinction between eligibility, official verification and application availability. Check `eligibilityNote`, `criteriaMetGuide`, `manualReviewGuide`, `officialReview`, and the window labels.
- Review the checklist counts, `markHeld`, `notApplicable`, `proofCount`, `stillNeeded`, and `hostelProof`. Check Hinglish spelling and register for `sawaal`, `Peechhe`, and `fir` across the flow.

Application interface copy lives under `frontend/locales/`. The Hindi and Hinglish JSON files can be edited locally and read on the next page load. The built-in English strings live in `en.ts`. Keep the existing IDs and named placeholders when editing. The v1 runtime files and schemas are unchanged. API responses keep their existing localized text fields and add locale maps for switching labels in place.
