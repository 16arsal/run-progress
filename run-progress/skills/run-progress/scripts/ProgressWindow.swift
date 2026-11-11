import AppKit
import Darwin

private enum Palette {
    static let panel = NSColor(srgbRed: 0.071, green: 0.075, blue: 0.102, alpha: 1)
    static let surface = NSColor(srgbRed: 0.112, green: 0.119, blue: 0.159, alpha: 1)
    static let line = NSColor(srgbRed: 0.192, green: 0.201, blue: 0.260, alpha: 1)
    static let text = NSColor(srgbRed: 0.953, green: 0.959, blue: 0.984, alpha: 1)
    static let muted = NSColor(srgbRed: 0.66, green: 0.69, blue: 0.76, alpha: 1)
    static let purple = NSColor(srgbRed: 0.75, green: 0.57, blue: 1, alpha: 1)
    static let green = NSColor(srgbRed: 0.31, green: 0.86, blue: 0.59, alpha: 1)
    static let yellow = NSColor(srgbRed: 1, green: 0.77, blue: 0.28, alpha: 1)
}

private func clockText(_ seconds: Int) -> String {
    seconds >= 3600
        ? String(format: "%d:%02d:%02d", seconds / 3600, seconds / 60 % 60, seconds % 60)
        : String(format: "%d:%02d", seconds / 60, seconds % 60)
}

private struct Run: Decodable {
    let agent: String
    let started: Double
    let updated: Double
    let state: String
    let activity: String
    let steps: [String]
    let completed: [String]
    let seconds: [Int]?
    let extra_steps: [String]?
    let extra_seconds: [String: Int]?
    let current_step: String?
    let checkpoint_since: Double?
    let checkpoint_durations: [String: Double]?
    let approval_since: Double?

    var active: Bool { state == "working" || state == "approval" }
    var allSteps: [String] { steps + (extra_steps ?? []) }
    var currentStep: String? { current_step ?? allSteps.first { !completed.contains($0) } }

    func estimates() -> [String: Int] {
        var result = extra_seconds ?? [:]
        if let seconds {
            for (step, budget) in zip(steps, seconds) { result[step] = budget }
        }
        return result.filter { $0.value > 0 }
    }

    func timeSpent(on step: String, now: Double) -> Double? {
        let recorded = checkpoint_durations?[step]
        guard step == currentStep, let start = checkpoint_since else { return recorded }
        let end = approval_since ?? (active ? now : updated)
        return (recorded ?? 0) + max(0, end - start)
    }
}

private enum Pace {
    case queued, unmeasured, fastest, onTime, onPace, over

    var color: NSColor {
        switch self {
        case .queued: return Palette.line
        case .unmeasured: return Palette.muted
        case .fastest: return Palette.purple
        case .onTime, .onPace: return Palette.green
        case .over: return Palette.yellow
        }
    }

    var label: String {
        switch self {
        case .queued: return "QUEUED"
        case .unmeasured: return "NO COMPARISON"
        case .fastest: return "FASTEST"
        case .onTime: return "ON TIME"
        case .onPace: return "ON PACE"
        case .over: return "OVER EST."
        }
    }

    static func fastest(in run: Run, estimates: [String: Int]) -> String? {
        var best: String?
        var bestRatio = 1.0
        for step in run.completed {
            guard let budget = estimates[step], let duration = run.checkpoint_durations?[step],
                  Int(duration) < budget else { continue }
            let ratio = duration / Double(budget)
            if ratio < bestRatio {
                best = step
                bestRatio = ratio
            }
        }
        return best
    }
}

private struct Sector {
    let name: String
    let code: String
    let budget: Int?
    let duration: Double?
    let done: Bool
    let pace: Pace

    init(name: String, code: String, budget: Int?, duration: Double?, done: Bool, fastest: String?) {
        self.name = name
        self.code = code
        self.budget = budget
        self.duration = duration
        self.done = done
        if let budget, let duration {
            if Int(duration) > budget {
                pace = .over
            } else if done {
                pace = name == fastest ? .fastest : .onTime
            } else {
                pace = .onPace
            }
        } else {
            pace = done || duration != nil ? .unmeasured : .queued
        }
    }

    var fraction: Double {
        if done { return 1 }
        guard let budget, let duration else { return 0 }
        return min(1, duration / Double(budget))
    }

    var elapsed: String { duration.map { clockText(Int($0)) } ?? "–:––" }
    var estimate: String { budget.map(clockText) ?? "–:––" }

    var description: String {
        "\(code), \(name). \(pace.label). Elapsed \(elapsed). Estimate \(estimate)."
    }
}

private final class FlippedView: NSView {
    override var isFlipped: Bool { true }
}

private func rectangle(_ rect: NSRect, color: NSColor, radius: CGFloat = 0) {
    color.setFill()
    NSBezierPath(roundedRect: rect, xRadius: radius, yRadius: radius).fill()
}

private final class LapTrack: NSView {
    var fraction = 0.0
    var finished = false
    var accent = Palette.text
    override var isFlipped: Bool { true }

    override func draw(_ dirtyRect: NSRect) {
        let finishX = bounds.width - 15
        rectangle(NSRect(x: 0, y: 17, width: finishX + 2, height: 1), color: Palette.line)
        rectangle(NSRect(x: 0, y: 17, width: finishX * fraction, height: 1), color: accent.withAlphaComponent(0.64))

        let flagInk = finished ? Palette.text : Palette.muted
        rectangle(NSRect(x: finishX, y: 2, width: 1, height: 15), color: flagInk)
        for row in 0..<3 {
            for column in 0..<4 {
                let color = (row + column).isMultiple(of: 2) ? flagInk : Palette.line
                rectangle(NSRect(x: finishX + 1 + CGFloat(column) * 3, y: 2 + CGFloat(row) * 3,
                                 width: 3, height: 3), color: color)
            }
        }

        let carX = (finishX - 26) * fraction
        let body = NSBezierPath()
        body.move(to: NSPoint(x: carX, y: 12))
        body.line(to: NSPoint(x: carX + 5, y: 12))
        body.line(to: NSPoint(x: carX + 8, y: 8))
        body.line(to: NSPoint(x: carX + 14, y: 8))
        body.line(to: NSPoint(x: carX + 17, y: 11))
        body.line(to: NSPoint(x: carX + 26, y: 13))
        body.line(to: NSPoint(x: carX + 26, y: 15))
        body.line(to: NSPoint(x: carX, y: 15))
        body.close()
        accent.setFill()
        body.fill()
        rectangle(NSRect(x: carX, y: 7, width: 5, height: 2), color: accent)
        rectangle(NSRect(x: carX + 1, y: 9, width: 1.5, height: 4), color: accent)
        for offset in [4.0, 19.0] {
            let wheel = NSRect(x: carX + offset, y: 12, width: 5.5, height: 5.5)
            rectangle(wheel, color: Palette.panel, radius: 2.75)
            rectangle(wheel.insetBy(dx: 1.15, dy: 1.15), color: Palette.muted, radius: 1.6)
        }
    }
}

private final class SectorButton: NSButton {
    static let barHeight: CGFloat = 27
    static let segmentGap: CGFloat = 2.6
    var segmentCount = 1
    var sector: Sector?
    var selectedSector = false
    var followedSector = false
    override var isFlipped: Bool { true }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    override func draw(_ dirtyRect: NSRect) {
        guard let sector else { return }
        let width = bounds.width
        let gap = Self.segmentGap
        let segmentWidth = (width - CGFloat(segmentCount - 1) * gap) / CGFloat(segmentCount)
        let filledSegments = sector.fraction * Double(segmentCount)
        for index in 0..<segmentCount {
            let amount = min(1, max(0, filledSegments - Double(index)))
            let color = Palette.line.blended(withFraction: amount, of: sector.pace.color) ?? Palette.line
            rectangle(NSRect(x: CGFloat(index) * (segmentWidth + gap), y: 4,
                             width: segmentWidth, height: Self.barHeight), color: color, radius: 1.8)
        }
        if followedSector {
            rectangle(NSRect(x: 0, y: 0, width: width, height: 1), color: Palette.muted)
        }
        if selectedSector {
            rectangle(NSRect(x: 0, y: 34, width: width, height: 13), color: Palette.surface, radius: 3)
        }
        let style = NSMutableParagraphStyle()
        style.alignment = .center
        (sector.code as NSString).draw(in: NSRect(x: 0, y: 34, width: width, height: 14), withAttributes: [
            .font: NSFont.monospacedSystemFont(ofSize: 10, weight: .semibold),
            .foregroundColor: selectedSector ? Palette.text : Palette.muted,
            .paragraphStyle: style,
        ])
    }
}

private final class ProgressWindow: NSObject, NSApplicationDelegate, NSWindowDelegate {
    private static let width: CGFloat = 368
    private static let height: CGFloat = 183
    private static let inset: CGFloat = 14

    private let source: URL
    private let chat: URL?
    private let panel = NSPanel(
        contentRect: NSRect(x: 0, y: 0, width: ProgressWindow.width, height: ProgressWindow.height),
        styleMask: [.titled, .closable, .nonactivatingPanel],
        backing: .buffered, defer: false
    )
    private let header = NSTextField(labelWithString: "")
    private let total = NSTextField(labelWithString: "")
    private let stepName = NSTextField(labelWithString: "")
    private let timerLabel = NSTextField(labelWithString: "")
    private let estimateLabel = NSTextField(labelWithString: "")
    private let paceLabel = NSTextField(labelWithString: "")
    private let radio = NSTextField(labelWithString: "")
    private let liveButton = NSButton(title: "GO LIVE", target: nil, action: nil)
    private let track = LapTrack()
    private let scroll = NSScrollView()
    private var sectors: [SectorButton] = []
    private var selectedName: String?
    private var followedName: String?
    private var timer: Timer?
    private var nextRadio = 0.0
    private var radioIndex = 0
    private var lastState: String?

    // Published F1 team radio, credited in the window and linked in references/hooks.md.
    private let radioLines = [
        "“Must be the water.”  ·  Bryan Bozzi",
        "“Have a tea break while you’re at it.”  ·  Lewis Hamilton",
        "“Just leave me alone, I know what to do.”  ·  Kimi Räikkönen",
        "“Not bad for a number two driver.”  ·  Mark Webber",
        "“Happy birthday to Will’s mum!”  ·  Lando Norris",
        "“Let’s add that to the words of wisdom.”  ·  Charles Leclerc"
    ].shuffled()

    init(source: URL, chat: URL?) {
        self.source = source
        self.chat = chat
    }

    private func ownsCurrentRun() -> Bool {
        guard let chat else { return true }
        guard let data = try? Data(contentsOf: chat),
              let pointer = try? JSONDecoder().decode(ChatPointer.self, from: data) else { return false }
        return pointer.enabled == true && pointer.id == source.deletingPathExtension().lastPathComponent
    }

    private func configure(_ label: NSTextField, frame: NSRect, size: CGFloat,
                           weight: NSFont.Weight = .medium, mono: Bool = false,
                           color: NSColor = Palette.text, right: Bool = false) {
        label.frame = frame
        label.font = mono ? .monospacedSystemFont(ofSize: size, weight: weight)
                          : .systemFont(ofSize: size, weight: weight)
        label.textColor = color
        label.alignment = right ? .right : .left
        label.lineBreakMode = .byTruncatingTail
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        guard ownsCurrentRun() else { NSApplication.shared.terminate(nil); return }
        panel.delegate = self
        panel.title = "Run Progress"
        panel.titleVisibility = .hidden
        panel.titlebarAppearsTransparent = true
        panel.isMovableByWindowBackground = true
        panel.isFloatingPanel = true
        panel.hidesOnDeactivate = false
        panel.appearance = NSAppearance(named: .darkAqua)
        panel.backgroundColor = Palette.panel
        panel.collectionBehavior = [.moveToActiveSpace, .fullScreenAuxiliary]
        panel.standardWindowButton(.miniaturizeButton)?.isHidden = true
        panel.standardWindowButton(.zoomButton)?.isHidden = true

        let x = Self.inset
        let w = Self.width - 2 * x
        let content = FlippedView(frame: NSRect(x: 0, y: 0, width: Self.width, height: Self.height))
        panel.contentView = content
        configure(header, frame: NSRect(x: x, y: 4, width: 150, height: 16), size: 11,
                  weight: .heavy, mono: true, color: Palette.purple)
        configure(total, frame: NSRect(x: x + 152, y: 4, width: w - 152, height: 16), size: 10,
                  weight: .semibold, mono: true, color: Palette.muted, right: true)
        configure(stepName, frame: NSRect(x: x, y: 28, width: w, height: 19), size: 14, weight: .semibold)
        configure(timerLabel, frame: NSRect(x: x, y: 50, width: 193, height: 38), size: 29,
                  weight: .semibold, mono: true)
        configure(estimateLabel, frame: NSRect(x: x + 197, y: 52, width: w - 197, height: 16), size: 11,
                  weight: .semibold, mono: true, right: true)
        configure(paceLabel, frame: NSRect(x: x + 197, y: 69, width: w - 197, height: 15), size: 10,
                  weight: .semibold, mono: true, right: true)
        configure(radio, frame: NSRect(x: x, y: 164, width: w, height: 14), size: 10, color: Palette.muted)

        liveButton.frame = NSRect(x: x + w - 64, y: 27, width: 64, height: 19)
        liveButton.font = .monospacedSystemFont(ofSize: 10, weight: .semibold)
        liveButton.bezelStyle = .roundRect
        liveButton.controlSize = .small
        liveButton.target = self
        liveButton.action = #selector(followLive)

        track.frame = NSRect(x: x, y: 88, width: w, height: 19)
        scroll.frame = NSRect(x: x, y: 109, width: w, height: 48)
        scroll.drawsBackground = false
        scroll.scrollerStyle = .overlay
        scroll.horizontalScrollElasticity = .none
        let divider = NSBox(frame: NSRect(x: x, y: 22, width: w, height: 1))
        divider.boxType = .custom
        divider.borderWidth = 0
        divider.fillColor = Palette.line
        for view in [header, total, divider, stepName, timerLabel, estimateLabel, paceLabel,
                     track, scroll, radio, liveButton] as [NSView] { content.addSubview(view) }

        refresh()
        if let frame = NSScreen.main?.visibleFrame {
            let offset = CGFloat(ProcessInfo.processInfo.processIdentifier % 5) * 8
            panel.setFrameTopLeftPoint(NSPoint(x: frame.maxX - panel.frame.width - 24 - offset,
                                               y: frame.maxY - 24 - offset))
        }
        panel.orderFrontRegardless()
        timer = Timer.scheduledTimer(withTimeInterval: 0.25, repeats: true) { [weak self] _ in self?.refresh() }
    }

    private func drawSectors(_ values: [Sector], selected: String?, current: String?) {
        if sectors.compactMap({ $0.sector?.name }) != values.map(\.name) {
            let gap = SectorButton.segmentGap
            let groupGap = 2 * gap
            let count = values.count
            let totalSegments = max(30, count)
            let gaps = CGFloat(totalSegments - count) * gap + CGFloat(max(0, count - 1)) * groupGap
            let minimumSegments = CGFloat(totalSegments / max(1, count))
            let minimumWidth = (24 - (minimumSegments - 1) * gap) / minimumSegments
            let segmentWidth = max(minimumWidth, (scroll.bounds.width - gaps) / CGFloat(totalSegments))
            let docWidth = count == 0 ? 0 : CGFloat(totalSegments) * segmentWidth + gaps
            let doc = FlippedView(frame: NSRect(x: 0, y: 0, width: docWidth, height: scroll.bounds.height))
            var x: CGFloat = 0
            var previousEnd = 0
            sectors = values.enumerated().map { index, sector in
                let end = ((index + 1) * totalSegments + count / 2) / count
                let segments = end - previousEnd
                let width = CGFloat(segments) * (segmentWidth + gap) - gap
                let button = SectorButton(frame: NSRect(x: x, y: 0, width: width, height: scroll.bounds.height))
                button.segmentCount = segments
                button.title = sector.code
                button.isBordered = false
                button.target = self
                button.action = #selector(pickSector(_:))
                button.sector = sector
                doc.addSubview(button)
                previousEnd = end
                x += width + groupGap
                return button
            }
            scroll.hasHorizontalScroller = docWidth > scroll.bounds.width + 0.5
            scroll.documentView = doc
        }
        for (button, sector) in zip(sectors, values) {
            button.sector = sector
            button.selectedSector = sector.name == selected
            button.followedSector = sector.name == current
            button.toolTip = sector.description
            button.setAccessibilityLabel(sector.description)
            button.needsDisplay = true
        }
        if followedName != selected {
            followedName = selected
            if let button = sectors.first(where: { $0.sector?.name == selected }) {
                button.scrollToVisible(button.bounds)
            }
        }
    }

    @objc private func pickSector(_ sender: SectorButton) {
        selectedName = selectedName == sender.sector?.name ? nil : sender.sector?.name
        refresh()
    }

    @objc private func followLive() {
        selectedName = nil
        refresh()
    }

    private func refresh() {
        guard ownsCurrentRun() else { panel.close(); return }
        guard let data = try? Data(contentsOf: source),
              let run = try? JSONDecoder().decode(Run.self, from: data) else { return }
        let now = Date().timeIntervalSince1970
        let estimates = run.estimates()
        let best = Pace.fastest(in: run, estimates: estimates)
        let done = Set(run.completed)
        let checkpoints = run.allSteps.enumerated().map { index, name in
            let code = index < run.steps.count ? "S\(index + 1)" : "X\(index - run.steps.count + 1)"
            return Sector(name: name, code: code, budget: estimates[name], duration: run.timeSpent(on: name, now: now),
                          done: done.contains(name), fastest: best)
        }
        let completed = checkpoints.filter(\.done).count
        let over = checkpoints.reduce(0) { total, sector in
            guard let budget = sector.budget, let duration = sector.duration else { return total }
            return total + max(0, Int(duration) - budget)
        }
        let activeSector = checkpoints.first { $0.name == run.currentStep }
        let lastSector = run.completed.last.flatMap { name in checkpoints.first { $0.name == name } }
        let pinned = checkpoints.first { $0.name == selectedName }
        let selected = pinned ?? activeSector ?? lastSector
        let elapsed = clockText(max(0, Int((run.active ? now : run.updated) - run.started)))
        let extraCount = run.extra_steps?.count ?? 0
        let crossed = run.state == "finished" && !checkpoints.isEmpty && completed == checkpoints.count
        let states = ["approval": "PAUSED", "waiting": "WAITING", "stopped": "STOPPED", "finished": "ENDED"]
        let brand = run.agent == "claude" ? "CLAUDE" : "CODEX"
        header.stringValue = crossed ? "CHEQUERED FLAG" : "QUALIFYING / " + brand
        let lapStatus = crossed ? "FINISHED" : states[run.state]
        // The header takes only the width of its text; the totals get the rest of the row
        // and tighten their separators before they would truncate.
        let rowWidth = Self.width - 2 * Self.inset
        func textWidth(_ label: NSTextField) -> CGFloat {
            ceil((label.stringValue as NSString).size(withAttributes: [.font: label.font as Any]).width) + 6
        }
        header.frame.size.width = min(rowWidth, textWidth(header))
        let room = max(0, rowWidth - header.frame.width - 6)
        total.frame = NSRect(x: Self.inset + rowWidth - room, y: 4, width: room, height: 16)
        for separator in ["  ·  ", " · "] {
            let parts = [lapStatus, checkpoints.isEmpty ? nil : "\(completed)/\(checkpoints.count)",
                         elapsed, over > 0 ? "+" + clockText(over) : nil]
            total.stringValue = parts.compactMap { $0 }.joined(separator: separator)
            if textWidth(total) <= room { break }
        }
        var timingDetails = "Completed sectors and total time elapsed."
        if over > 0 { timingDetails += " Combined time over estimate: \(clockText(over))." }
        if extraCount > 0 { timingDetails += " \(extraCount) extra sectors, labeled X in the strip." }
        total.toolTip = timingDetails

        let w = Self.width - 2 * Self.inset
        liveButton.isHidden = pinned == nil || activeSector == nil
        stepName.frame.size.width = liveButton.isHidden ? w : w - 71
        stepName.stringValue = selected.map { "\($0.code)   \($0.name)" } ?? run.activity
        if let selected, pinned == nil, selected.name == activeSector?.name, run.activity != selected.name {
            stepName.stringValue = "\(selected.code)   \(run.activity)"
        }
        stepName.toolTip = selected?.description
        if let selected {
            let timing = NSMutableAttributedString(string: selected.elapsed, attributes: [
                .font: NSFont.monospacedSystemFont(ofSize: 29, weight: .semibold),
                .foregroundColor: Palette.text,
            ])
            timing.append(NSAttributedString(string: "  ELAPSED", attributes: [
                .font: NSFont.monospacedSystemFont(ofSize: 9, weight: .semibold),
                .foregroundColor: Palette.muted,
            ]))
            timerLabel.attributedStringValue = timing
            estimateLabel.stringValue = "EST.  " + selected.estimate
            paceLabel.stringValue = selected.pace.label
            paceLabel.textColor = selected.pace == .queued ? Palette.muted : selected.pace.color
        } else {
            timerLabel.stringValue = elapsed
            estimateLabel.stringValue = ""
            paceLabel.stringValue = lapStatus ?? "OUT LAP"
            paceLabel.textColor = Palette.muted
        }

        let distance = Double(completed) + min(0.93, activeSector?.fraction ?? 0)
        track.fraction = checkpoints.isEmpty ? 0 : min(crossed ? 1 : 0.985, distance / Double(checkpoints.count))
        track.accent = activeSector.flatMap { $0.pace == .queued ? nil : $0.pace.color } ?? Palette.text
        track.finished = crossed
        track.needsDisplay = true
        drawSectors(checkpoints, selected: selected?.name, current: run.active ? activeSector?.name : nil)
        if run.state != lastState || now >= nextRadio {
            let line = radioLines[radioIndex % radioLines.count]
            radioIndex += 1
            nextRadio = now + 18
            lastState = run.state
            radio.stringValue = "RADIO   " + line
            radio.toolTip = line
        }
    }

    func windowWillClose(_ notification: Notification) {
        timer?.invalidate()
        NSApplication.shared.terminate(nil)
    }
}

private struct ChatPointer: Decodable {
    let id: String?
    let enabled: Bool?
}

private let arguments = CommandLine.arguments
guard arguments.count == 2 || arguments.count == 4 else { exit(2) }
private let source = URL(fileURLWithPath: arguments[1])
private let chat = arguments.count == 4 ? URL(fileURLWithPath: arguments[2]) : nil
private let lockPath = chat == nil ? source.path + ".window" : arguments[3]
private let viewerLock = open(lockPath, O_CREAT | O_WRONLY, 0o600)
// A replacement waits for the previous window to close before displaying.
guard viewerLock >= 0, flock(viewerLock, chat == nil ? LOCK_EX | LOCK_NB : LOCK_EX) == 0 else { exit(0) }
let app = NSApplication.shared
private let window = ProgressWindow(source: source, chat: chat)
app.setActivationPolicy(.accessory)
app.delegate = window
app.run()
