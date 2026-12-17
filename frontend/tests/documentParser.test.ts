import assert from "node:assert/strict";
import test from "node:test";
import { deflateRawSync, deflateSync } from "node:zlib";

import {
  identifyDocumentType,
  matchesChecklistDocument,
  parseLocalAttachment,
  redactSensitivePreview,
} from "../lib/documentParser.ts";

function buildStoredDocx(xmlContent: string): ArrayBuffer {
  const nameBytes = new TextEncoder().encode("word/document.xml");
  const payload = deflateRawSync(Buffer.from(xmlContent, "utf8"));
  const header = new Uint8Array(30 + nameBytes.length + payload.length);
  const view = new DataView(header.buffer);
  view.setUint32(0, 0x04034b50, true);
  view.setUint16(8, 8, true); // deflate
  view.setUint32(18, payload.length, true);
  view.setUint32(22, Buffer.byteLength(xmlContent), true);
  view.setUint16(26, nameBytes.length, true);
  view.setUint16(28, 0, true);
  header.set(nameBytes, 30);
  header.set(payload, 30 + nameBytes.length);
  return header.buffer;
}

function buildTextPdf(text: string): ArrayBuffer {
  const streamContent = `BT /F1 12 Tf 72 720 Td (${text}) Tj ET`;
  const compressed = deflateSync(Buffer.from(streamContent, "latin1"));
  const prefix = Buffer.from(
    "%PDF-1.4\n1 0 obj\n<< /Filter /FlateDecode /Length " + compressed.length + " >>\nstream\n",
    "latin1",
  );
  const suffix = Buffer.from("\nendstream\nendobj\n%%EOF", "latin1");
  const full = Buffer.concat([prefix, compressed, suffix]);
  return full.buffer.slice(full.byteOffset, full.byteOffset + full.byteLength);
}

test("parses TXT income certificate locally and redacts PII", async () => {
  const content = "Government Income Certificate. Annual Income Rs 85000. Phone 9876543210. Aadhaar 1234 5678 9012.";
  const parsed = await parseLocalAttachment(
    {
      name: "income_cert.txt",
      size: content.length,
      type: "text/plain",
      text: async () => content,
      arrayBuffer: async () => new TextEncoder().encode(content).buffer,
    },
    "att-1",
  );
  assert.equal(parsed.detectedType, "income_certificate");
  assert.equal(parsed.confirmed, true);
  assert.equal(parsed.isScanned, false);
  assert.ok(!parsed.previewSnippet.includes("9876543210"));
  assert.ok(!parsed.previewSnippet.includes("1234 5678 9012"));
});

test("parses DOCX locally and identifies bonafide admission letter", async () => {
  const buf = buildStoredDocx(
    "<w:document><w:body><w:p><w:r><w:t>Bonafide Student Admission Letter for B.Tech</w:t></w:r></w:p></w:body></w:document>",
  );
  const parsed = await parseLocalAttachment(
    {
      name: "college_doc.docx",
      size: buf.byteLength,
      type: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
      text: async () => "",
      arrayBuffer: async () => buf,
    },
    "att-2",
  );
  assert.equal(parsed.detectedType, "bonafide_certificate");
  assert.equal(parsed.confirmed, true);
});

test("parses text-based PDF and flags scanned PDF for manual selection", async () => {
  const textPdf = buildTextPdf("Caste Certificate OBC Non Creamy Layer");
  const parsedText = await parseLocalAttachment(
    {
      name: "caste.pdf",
      size: textPdf.byteLength,
      type: "application/pdf",
      text: async () => "",
      arrayBuffer: async () => textPdf,
    },
    "att-3",
  );
  assert.equal(parsedText.detectedType, "caste_certificate");
  assert.equal(parsedText.isScanned, false);

  const scannedRaw = Buffer.from("%PDF-1.4\n1 0 obj << /Subtype /Image >> endobj\n%%EOF", "latin1");
  const parsedScanned = await parseLocalAttachment(
    {
      name: "scan.pdf",
      size: scannedRaw.byteLength,
      type: "application/pdf",
      text: async () => "",
      arrayBuffer: async () => scannedRaw.buffer.slice(scannedRaw.byteOffset, scannedRaw.byteOffset + scannedRaw.byteLength),
    },
    "att-4",
  );
  assert.equal(parsedScanned.isScanned, true);
  assert.equal(parsedScanned.confirmed, false);
});

test("matches confirmed document types against scheme checklist items", () => {
  const confirmed = new Set(["income_certificate" as const, "aadhaar" as const]);
  assert.equal(matchesChecklistDocument("Family Income Certificate", confirmed), true);
  assert.equal(matchesChecklistDocument("Aadhaar Card / Identity Proof", confirmed), true);
  assert.equal(matchesChecklistDocument("Hostel Fee Receipt", confirmed), false);
  assert.equal(identifyDocumentType("Ration Card NFSA").type, "ration_card");
  assert.ok(!redactSensitivePreview("PAN ABCDE1234F").includes("ABCDE1234F"));
});
