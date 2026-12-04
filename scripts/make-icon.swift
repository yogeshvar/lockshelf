// Draws the Lockshelf icon (1024x1024 PNG): a padlock standing on a shelf.
// Usage: swift scripts/make-icon.swift out.png
import AppKit

let out = CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : "icon.png"
let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: 1024, pixelsHigh: 1024, bitsPerSample: 8,
                           samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                           bytesPerRow: 0, bitsPerPixel: 0)!
NSGraphicsContext.saveGraphicsState()
NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
func rgb(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat) -> NSColor { NSColor(srgbRed: r, green: g, blue: b, alpha: 1) }
func box(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ r: CGFloat) -> NSBezierPath {
    NSBezierPath(roundedRect: NSRect(x: x, y: y, width: w, height: h), xRadius: r, yRadius: r)
}

// macOS icon grid: 824pt body inside 1024, corner radius ~185.
NSGradient(starting: rgb(0.10, 0.20, 0.24), ending: rgb(0.16, 0.36, 0.40))!.draw(in: box(100, 100, 824, 824, 185), angle: 90)

let cream = rgb(0.96, 0.93, 0.84)
// shackle
let shackle = NSBezierPath()
shackle.move(to: NSPoint(x: 402, y: 560))
shackle.line(to: NSPoint(x: 402, y: 640))
shackle.appendArc(withCenter: NSPoint(x: 512, y: 640), radius: 110, startAngle: 180, endAngle: 0, clockwise: true)
shackle.line(to: NSPoint(x: 622, y: 560))
shackle.lineWidth = 56
cream.setStroke(); shackle.stroke()
// body, keyhole, shelf
rgb(0.95, 0.70, 0.30).setFill(); box(332, 332, 360, 270, 44).fill()
rgb(0.10, 0.20, 0.24).setFill()
NSBezierPath(ovalIn: NSRect(x: 476, y: 456, width: 72, height: 72)).fill(); box(494, 390, 36, 100, 18).fill()
cream.setFill(); box(220, 276, 584, 56, 20).fill()

NSGraphicsContext.restoreGraphicsState()
try! rep.representation(using: .png, properties: [:])!.write(to: URL(fileURLWithPath: out))
print("wrote \(out)")
