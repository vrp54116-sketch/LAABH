/**
 * Local-only document parser & type identifier for TXT, DOCX, and text-based PDFs.
 *
 * All parsing runs 100% locally in the browser (or Node test runtime).
 * Private documents and personal information are NEVER sent to external AI services.
 */

import type { Locale } from "./searchState";

export type DocumentTypeId =
  | "aadhaar"
  | "income_certificate"
  | "caste_certificate"
  | "domicile_certificate"
  | "bonafide_certificate"
  | "marksheet"
  | "bank_passbook"
  | "ration_card"
  | "land_record"
  | "disability_certificate"
  | "hostel_receipt"
  | "pan_card"
  | "unknown";

export interface DocumentTypeOption {
  id: DocumentTypeId;
  labels: Record<Locale, string>;
  matchKeywords: string[];
}

export const DOCUMENT_TYPE_OPTIONS: DocumentTypeOption[] = [
  {
    id: "aadhaar",
    labels: { en: "Aadhaar Card", hi: "आधार कार्ड", "hi-Latn": "Aadhaar Card" },
    matchKeywords: ["aadhaar", "aadhar", "uidai", "identity", "आधार"],
  },
  {
    id: "income_certificate",
    labels: { en: "Income Certificate", hi: "आय प्रमाण पत्र", "hi-Latn": "Income Certificate" },
    matchKeywords: ["income", "आय"],
  },
  {
    id: "caste_certificate",
    labels: { en: "Caste / Category Certificate", hi: "जाति प्रमाण पत्र", "hi-Latn": "Caste Certificate" },
    matchKeywords: ["caste", "category", "sc", "st", "obc", "ews", "ebc", "sebc", "जाति"],
  },
  {
    id: "domicile_certificate",
    labels: { en: "Domicile / Residence Certificate", hi: "निवास / अधिवास प्रमाण पत्र", "hi-Latn": "Domicile Certificate" },
    matchKeywords: ["domicile", "residence", "resident", "निवास", "अधिवास"],
  },
  {
    id: "bonafide_certificate",
    labels: { en: "Bonafide / Admission / Fee Receipt", hi: "बोनाफाइड / प्रवेश / शुल्क रसीद", "hi-Latn": "Bonafide / Admission Letter" },
    matchKeywords: ["bonafide", "admission", "enrollment", "enrolment", "fee receipt", "tuition", "institute", "college", "प्रवेश"],
  },
  {
    id: "marksheet",
    labels: { en: "Marksheet / Qualifying Exam", hi: "अंकतालिका / परीक्षा प्रमाण पत्र", "hi-Latn": "Marksheet" },
    matchKeywords: ["marksheet", "mark sheet", "marks", "academic", "qualification", "passing", "अंकतालिका"],
  },
  {
    id: "bank_passbook",
    labels: { en: "Bank Passbook / Account Proof", hi: "बैंक पासबुक", "hi-Latn": "Bank Passbook" },
    matchKeywords: ["bank", "passbook", "account", "ifsc", "बैंक"],
  },
  {
    id: "ration_card",
    labels: { en: "Ration Card", hi: "राशन कार्ड", "hi-Latn": "Ration Card" },
    matchKeywords: ["ration", "bpl", "nfsa", "राशन"],
  },
  {
    id: "land_record",
    labels: { en: "Land Record / 7-12 / Khatauni", hi: "भूमि अभिलेख / खतौनी", "hi-Latn": "Land Record / Khatauni" },
    matchKeywords: ["land", "khatauni", "khasra", "7/12", "ror", "jamabandi", "भूमि", "खतौनी"],
  },
  {
    id: "disability_certificate",
    labels: { en: "Disability / UDID Certificate", hi: "दिव्यांग प्रमाण पत्र", "hi-Latn": "Disability Certificate" },
    matchKeywords: ["disability", "udid", "divyang", "दिव्यांग"],
  },
  {
    id: "hostel_receipt",
    labels: { en: "Hostel / Rent Receipt", hi: "छात्रावास / किराया रसीद", "hi-Latn": "Hostel / Rent Receipt" },
    matchKeywords: ["hostel", "rent", "accommodation", "lodging", "mess", "छात्रावास"],
  },
  {
    id: "pan_card",
    labels: { en: "PAN Card", hi: "पैन कार्ड", "hi-Latn": "PAN Card" },
    matchKeywords: ["pan", "permanent account number", "पैन"],
  },
];

export interface ParsedAttachmentResult {
  id: string;
  name: string;
  size: number;
  mimeType: string;
  extension: "pdf" | "docx" | "txt";
  detectedType: DocumentTypeId;
  confirmedType: DocumentTypeId;
  confirmed: boolean;
  isScanned: boolean;
  previewSnippet: string;
  extractedHints: string[];
  error?: string;
}

const PII_REDACT_PATTERNS: Array<[RegExp, string]> = [
  [/\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b/g, "[REDACTED-ID]"],
  [/\b[A-Z]{5}\d{4}[A-Z]\b/g, "[REDACTED-PAN]"],
  [/\b(?:\+91[\s-]?)?[6-9]\d{9}\b/g, "[REDACTED-PHONE]"],
  [/\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/gi, "[REDACTED-EMAIL]"],
];

export function redactSensitivePreview(text: string): string {
  let clean = text.replace(/\s+/g, " ").trim();
  for (const [pattern, replacement] of PII_REDACT_PATTERNS) {
    clean = clean.replace(pattern, replacement);
  }
  return clean.slice(0, 180);
}

const DETECTION_RULES: Array<{ id: DocumentTypeId; patterns: RegExp[] }> = [
  { id: "aadhaar", patterns: [/\baadhaar\b/i, /\baadhar\b/i, /\buidai\b/i, /आधार/] },
  { id: "income_certificate", patterns: [/\bincome certificate\b/i, /\bannual income\b/i, /\btahsildar\b/i, /\btehsildar\b/i, /आय प्रमाण/] },
  { id: "caste_certificate", patterns: [/\bcaste certificate\b/i, /\bscheduled caste\b/i, /\bscheduled tribe\b/i, /\bobc\b/i, /\bews\b/i, /\bsebc\b/i, /जाति प्रमाण/] },
  { id: "domicile_certificate", patterns: [/\bdomicile\b/i, /\bresidence certificate\b/i, /निवास प्रमाण/, /अधिवास/] },
  { id: "bonafide_certificate", patterns: [/\bbonafide\b/i, /\badmission letter\b/i, /\bfee receipt\b/i, /\benrollment\b/i, /बोनाफाइड/, /प्रवेश/] },
  { id: "marksheet", patterns: [/\bmarksheet\b/i, /\bmark sheet\b/i, /\bcgpa\b/i, /\bexamination\b/i, /अंकतालिका/, /मार्कशीट/] },
  { id: "bank_passbook", patterns: [/\bpassbook\b/i, /\bifsc\b/i, /\bbank account\b/i, /बैंक पासबुक/] },
  { id: "ration_card", patterns: [/\bration card\b/i, /\bnfsa\b/i, /\bantyodaya\b/i, /राशन कार्ड/] },
  { id: "land_record", patterns: [/\bkhatauni\b/i, /\bkhasra\b/i, /\bjamabandi\b/i, /\b7\/12\b/i, /\bland record\b/i, /खतौनी/, /खसरा/] },
  { id: "disability_certificate", patterns: [/\bdisability\b/i, /\budid\b/i, /\bdivyang\b/i, /दिव्यांग/, /विकलांग/] },
  { id: "hostel_receipt", patterns: [/\bhostel\b/i, /\brent agreement\b/i, /\blodging\b/i, /छात्रावास/] },
  { id: "pan_card", patterns: [/\bpermanent account number\b/i, /\bincome tax department\b/i, /\bpan card\b/i, /पैन कार्ड/] },
];

export function identifyDocumentType(text: string, fileName = ""): {
  type: DocumentTypeId;
  hints: string[];
} {
  let bestType: DocumentTypeId = "unknown";
  let bestScore = 0;
  const hints: string[] = [];

  for (const rule of DETECTION_RULES) {
    let score = 0;
    for (const p of rule.patterns) {
      if (p.test(fileName)) score += 2;
      if (p.test(text)) score += 1;
    }
    if (score > 0) {
      const opt = DOCUMENT_TYPE_OPTIONS.find((o) => o.id === rule.id);
      if (opt) hints.push(opt.labels.en);
      if (score > bestScore) {
        bestScore = score;
        bestType = rule.id;
      }
    }
  }
  return { type: bestType, hints };
}

async function inflateBytes(data: Uint8Array, format: "deflate" | "deflate-raw"): Promise<Uint8Array | null> {
  if (typeof DecompressionStream === "undefined") return null;
  try {
    const ds = new DecompressionStream(format);
    const writer = ds.writable.getWriter();
    const copy = new Uint8Array(data.byteLength);
    copy.set(data);
    await writer.write(copy);
    await writer.close();
    const out = await new Response(ds.readable).arrayBuffer();
    return new Uint8Array(out);
  } catch {
    return null;
  }
}

export async function extractDocxText(buffer: ArrayBuffer): Promise<string> {
  const bytes = new Uint8Array(buffer);
  const view = new DataView(buffer);
  let offset = 0;

  while (offset + 30 <= bytes.length) {
    const sig = view.getUint32(offset, true);
    if (sig !== 0x04034b50) break;
    const compression = view.getUint16(offset + 8, true);
    const compressedSize = view.getUint32(offset + 18, true);
    const nameLen = view.getUint16(offset + 26, true);
    const extraLen = view.getUint16(offset + 28, true);
    const nameBytes = bytes.subarray(offset + 30, offset + 30 + nameLen);
    const entryName = new TextDecoder().decode(nameBytes);
    const dataStart = offset + 30 + nameLen + extraLen;
    const dataEnd = compressedSize > 0 ? dataStart + compressedSize : bytes.length;

    if (entryName === "word/document.xml") {
      const payload = bytes.subarray(dataStart, Math.min(dataEnd, bytes.length));
      let xmlBytes: Uint8Array | null = null;
      if (compression === 0) {
        xmlBytes = payload;
      } else if (compression === 8) {
        xmlBytes = await inflateBytes(payload, "deflate-raw");
      }
      if (!xmlBytes) return "";
      const xml = new TextDecoder("utf-8", { fatal: false }).decode(xmlBytes);
      return xml
        .replace(/<\/w:p>/g, "\n")
        .replace(/<[^>]+>/g, " ")
        .replace(/&amp;/g, "&")
        .replace(/&lt;/g, "<")
        .replace(/&gt;/g, ">")
        .replace(/\s+/g, " ")
        .trim();
    }

    if (compressedSize === 0) break;
    offset = dataEnd;
  }
  return "";
}

function decodePdfLiteralStrings(content: string): string {
  const parts: string[] = [];
  const tjMatches = content.match(/\((?:\\.|[^\\()])*\)\s*Tj/g) ?? [];
  for (const m of tjMatches) {
    const inner = m.slice(1, m.lastIndexOf(")"));
    parts.push(inner.replace(/\\([()\\])/g, "$1"));
  }
  const arrayMatches = content.match(/\[[^\]]*\]\s*TJ/g) ?? [];
  for (const arr of arrayMatches) {
    const innerStrings = arr.match(/\((?:\\.|[^\\()])*\)/g) ?? [];
    parts.push(
      innerStrings
        .map((s) => s.slice(1, -1).replace(/\\([()\\])/g, "$1"))
        .join(""),
    );
  }
  return parts.join(" ").replace(/\s+/g, " ").trim();
}

export async function extractPdfText(buffer: ArrayBuffer): Promise<{ text: string; isScanned: boolean }> {
  const raw = new TextDecoder("latin1").decode(new Uint8Array(buffer));
  const hasImageObjects = /\/Subtype\s*\/Image/.test(raw);
  const collected: string[] = [];

  // Direct text operators (uncompressed PDFs)
  const direct = decodePdfLiteralStrings(raw);
  if (direct) collected.push(direct);

  // FlateDecode streams
  const bytes = new Uint8Array(buffer);
  let searchFrom = 0;
  while (searchFrom < raw.length) {
    const streamIdx = raw.indexOf("stream", searchFrom);
    if (streamIdx === -1) break;
    let dataStart = streamIdx + 6;
    if (raw[dataStart] === "\r" && raw[dataStart + 1] === "\n") dataStart += 2;
    else if (raw[dataStart] === "\n" || raw[dataStart] === "\r") dataStart += 1;

    const endIdx = raw.indexOf("endstream", dataStart);
    if (endIdx === -1) break;

    const dictWindow = raw.slice(Math.max(0, streamIdx - 256), streamIdx);
    if (/\/FlateDecode/.test(dictWindow)) {
      let trimmedEnd = endIdx;
      while (trimmedEnd > dataStart && (bytes[trimmedEnd - 1] === 10 || bytes[trimmedEnd - 1] === 13)) {
        trimmedEnd -= 1;
      }
      const slice = bytes.subarray(dataStart, trimmedEnd);
      const inflated =
        (await inflateBytes(slice, "deflate")) ??
        (await inflateBytes(slice, "deflate-raw"));
      if (inflated) {
        const decodedStream = new TextDecoder("latin1").decode(inflated);
        const text = decodePdfLiteralStrings(decodedStream);
        if (text) collected.push(text);
      }
    }
    searchFrom = endIdx + 9;
  }

  const text = collected.join(" ").replace(/\s+/g, " ").trim();
  const readableLetters = (text.match(/[A-Za-z\u0900-\u097F]/g) ?? []).length;
  const isScanned = readableLetters < 20 && (hasImageObjects || bytes.length > 0);
  return { text, isScanned };
}

export async function parseLocalAttachment(
  file: { name: string; size: number; type: string; arrayBuffer: () => Promise<ArrayBuffer>; text: () => Promise<string> },
  id: string,
): Promise<ParsedAttachmentResult> {
  const lower = file.name.toLowerCase();
  const extension: "pdf" | "docx" | "txt" | null = lower.endsWith(".pdf")
    ? "pdf"
    : lower.endsWith(".docx")
      ? "docx"
      : lower.endsWith(".txt")
        ? "txt"
        : null;

  if (!extension) {
    return {
      id,
      name: file.name,
      size: file.size,
      mimeType: file.type || "application/octet-stream",
      extension: "txt",
      detectedType: "unknown",
      confirmedType: "unknown",
      confirmed: false,
      isScanned: false,
      previewSnippet: "",
      extractedHints: [],
      error: "unsupported_format",
    };
  }

  let extractedText = "";
  let isScanned = false;

  if (extension === "txt") {
    extractedText = await file.text();
  } else if (extension === "docx") {
    extractedText = await extractDocxText(await file.arrayBuffer());
  } else if (extension === "pdf") {
    const res = await extractPdfText(await file.arrayBuffer());
    extractedText = res.text;
    isScanned = res.isScanned;
  }

  const { type, hints } = identifyDocumentType(extractedText, file.name);
  const previewSnippet = redactSensitivePreview(extractedText);

  return {
    id,
    name: file.name,
    size: file.size,
    mimeType: file.type || extension,
    extension,
    detectedType: type,
    confirmedType: type,
    confirmed: type !== "unknown" && !isScanned,
    isScanned,
    previewSnippet,
    extractedHints: hints,
  };
}

export function matchesChecklistDocument(
  docLabelOrId: string,
  confirmedDocTypes: Set<DocumentTypeId>,
): boolean {
  if (confirmedDocTypes.size === 0) return false;
  const lowered = docLabelOrId.toLowerCase();
  for (const typeId of confirmedDocTypes) {
    if (typeId === "unknown") continue;
    const spec = DOCUMENT_TYPE_OPTIONS.find((o) => o.id === typeId);
    if (!spec) continue;
    if (spec.matchKeywords.some((kw) => lowered.includes(kw.toLowerCase()))) {
      return true;
    }
  }
  return false;
}

export function documentTypeLabel(typeId: DocumentTypeId, locale: Locale): string {
  if (typeId === "unknown") {
    return locale === "hi"
      ? "अज्ञात दस्तावेज़ (कृपया चुनें)"
      : locale === "hi-Latn"
        ? "Unknown document (please select)"
        : "Unknown document (please select)";
  }
  const spec = DOCUMENT_TYPE_OPTIONS.find((o) => o.id === typeId);
  return spec?.labels[locale] ?? spec?.labels.en ?? typeId;
}
