// every picture AVFoundation (VideoToolbox) decodes from a file, as the MD5 of its NV12
import AVFoundation
import CryptoKit
let asset = AVURLAsset(url: URL(fileURLWithPath: CommandLine.arguments[1]))
let track = asset.tracks(withMediaType: .video)[0]
let reader = try! AVAssetReader(asset: asset)
let out = AVAssetReaderTrackOutput(track: track, outputSettings: [
  kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange])
reader.add(out)
guard reader.startReading() else { print("cannot start:", reader.error ?? "?"); exit(1) }
let dump = CommandLine.arguments.count > 2 ? CommandLine.arguments[2] : nil
while let s = out.copyNextSampleBuffer() {
  guard let b = CMSampleBufferGetImageBuffer(s) else { continue }
  CVPixelBufferLockBaseAddress(b, .readOnly)
  var h = Insecure.MD5()
  for p in 0..<2 {
    let base = CVPixelBufferGetBaseAddressOfPlane(b, p)!, stride = CVPixelBufferGetBytesPerRowOfPlane(b, p)
    let rows = p == 0 ? 1080 : 540
    for y in 0..<rows { h.update(bufferPointer: UnsafeRawBufferPointer(start: base + y * stride, count: 1920)) }
  }
  if let dump {
    var d = Data()
    for p in 0..<2 {
      let base = CVPixelBufferGetBaseAddressOfPlane(b, p)!, stride = CVPixelBufferGetBytesPerRowOfPlane(b, p)
      for y in 0..<(p == 0 ? 1080 : 540) { d.append(Data(bytes: base + y * stride, count: 1920)) }
    }
    try! d.write(to: URL(fileURLWithPath: dump)); exit(0)
  }
  CVPixelBufferUnlockBaseAddress(b, .readOnly)
  print(h.finalize().map { String(format: "%02x", $0) }.joined())
}
if reader.status != .completed { print("ended:", reader.error ?? "?"); exit(1) }
