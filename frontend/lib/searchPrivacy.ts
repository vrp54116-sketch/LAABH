// These patterns flag common contact details, PAN and IFSC codes, labelled
// identifiers, and long digit runs including grouped Unicode digits.
const sensitiveDetails = new RegExp([
  String.raw`[\p{L}\p{N}_.+-]+@[\p{L}\p{N}.-]+\.\p{L}{2,}`,
  String.raw`\b[a-z]{5}[0-9]{4}[a-z]\b`,
  String.raw`\b[a-z]{4}0[a-z0-9]{6}\b`,
  String.raw`\b(?:aadh?aar|uid(?:ai)?|pan|account|passport|voter\s+id|phone|mobile|ifsc)\s*(?:number\b|no\.?|#|id\b)?\s*[:=]?\s*[a-z]{0,5}\p{Nd}[\p{Nd}a-z-]*(?:[\s.-]+\p{Nd}+)*`,
  String.raw`\+?\p{Nd}(?:[\p{Nd}\s().-]*\p{Nd})?`,
].join("|"), "giu");

export function prepareSearch(text: string) {
  let hasSensitiveDetails = false;
  const phrase = text.normalize("NFKC").replace(sensitiveDetails, (match) => {
    // Preserve short unlabelled numbers such as school years and class levels.
    if (/^[+\p{Nd}]/u.test(match) && (match.match(/\p{Nd}/gu)?.length ?? 0) < 7) return match;
    hasSensitiveDetails = true;
    return " ";
  }).replace(/\s+/g, " ").trim();
  return { phrase, hasSensitiveDetails };
}
