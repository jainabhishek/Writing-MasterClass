import Foundation
import PDFKit
import Vision
import AppKit
// usage: pdf2txt in.pdf out.txt   -> PDF comments as [comment: ...]; per-page text; OCR when a page's text layer has < 15 words
let a = CommandLine.arguments
guard a.count == 3, let doc = PDFDocument(url: URL(fileURLWithPath: a[1])) else { print("FAIL open \(a[1])"); exit(1) }
func words(_ s: String) -> Int { s.split{ $0.isWhitespace }.count }
var out = "", notes = 0, ocrPages = 0, layerWords = 0, ocrWords = 0, empty: [Int] = []
for i in 0..<doc.pageCount {
  autoreleasepool {
    let p = doc.page(at: i)!
    var t = p.string ?? ""
    var src = "text"
    if words(t) < 15 {
      let b = p.bounds(for: .cropBox)
      let scale = 2200.0 / max(b.width, b.height)
      let img = p.thumbnail(of: NSSize(width: b.width*scale, height: b.height*scale), for: .cropBox)
      if let cg = img.cgImage(forProposedRect: nil, context: nil, hints: nil) {
        let r = VNRecognizeTextRequest(); r.recognitionLevel = .accurate; r.usesLanguageCorrection = true
        // Vision can fail for a moment when several processes start it together.
        for attempt in 1...5 {
          do { try VNImageRequestHandler(cgImage: cg).perform([r]); break }
          catch {
            if attempt == 5 { print("FAIL OCR page \(i+1): \(error)"); exit(1) }
            Thread.sleep(forTimeInterval: 0.5 * Double(attempt))
          }
        }
        let o = (r.results ?? []).compactMap{ $0.topCandidates(1).first?.string }.joined(separator: "\n")
        if words(o) > words(t) { t = o; src = "ocr"; ocrPages += 1 }
      } else { print("FAIL render page \(i+1)"); exit(1) }
    }
    for n in p.annotations {
      if let c = n.contents?.trimmingCharacters(in: .whitespacesAndNewlines), !c.isEmpty {
        t += "\n[comment: " + c.split(whereSeparator: { $0.isWhitespace }).joined(separator: " ") + "]"; notes += 1
      }
    }
    if src == "ocr" { ocrWords += words(t) } else { layerWords += words(t) }
    if words(t) < 5 { empty.append(i+1) }
    out += "\n=== PAGE \(i+1) [\(src)] ===\n" + t + "\n"
  }
}
// PDF comments can hold null bytes, which make grep treat the capture as binary.
out = String(String.UnicodeScalarView(out.unicodeScalars.filter { $0.value >= 32 || $0 == "\n" || $0 == "\t" }))
try! out.write(toFile: a[2], atomically: true, encoding: .utf8)
print("\(URL(fileURLWithPath: a[1]).lastPathComponent)|pages=\(doc.pageCount)|text=\(layerWords)|ocr=\(ocrWords)|ocrPages=\(ocrPages)|comments=\(notes)|near-empty=\(empty)")
