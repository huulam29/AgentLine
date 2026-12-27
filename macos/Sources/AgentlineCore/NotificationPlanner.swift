import Foundation

/// Something worth a user notification.
public enum EngineEvent: Sendable, Equatable {
    case approvalNeeded(Approval)
    case runFinished(RunSummary)  // done, dead or needs-review

    /// What makes it unique: an execution id for gates, run id + status for runs.
    public var dedupeKey: String {
        switch self {
        case .approvalNeeded(let a): return "gate:\(a.executionId)"
        case .runFinished(let r): return "run:\(r.id):\(r.status)"
        }
    }

    public var title: String {
        switch self {
        case .approvalNeeded(let a):
            if let list = a.list?.title { return "Approval needed: \(list)" }
            return "Approval needed: \(Self.called(a.title, a.pipeline, a.ticketKey))"
        case .runFinished(let r):
            let what = ["done": "Finished", "dead": "Failed", "needs-review": "Needs you"][r.status] ?? r.status
            return "\(what): \(Self.called(r.title, r.flow, r.ticketKey))"
        }
    }

    public var body: String {
        switch self {
        case .approvalNeeded(let a):
            let asks = Self.plain(a.prompt ?? "")
            return asks.isEmpty ? "\(Self.words(a.pipeline)) waits for your decision." : asks
        case .runFinished(let r):
            if let e = r.error, !e.isEmpty { return String(e.prefix(200)) }
            return Self.words(r.flow)
        }
    }

    /// What the run is called; without a name yet, its pipeline and ticket (web `lib/notify.ts`).
    static func called(_ title: String?, _ pipeline: String, _ ticket: String?) -> String {
        if let title, !title.isEmpty { return title }
        return [words(pipeline), ticket].compactMap { $0 }.joined(separator: " ")
    }

    /// "weekly-update" -> "Weekly update".
    static func words(_ name: String) -> String {
        let s = name.replacingOccurrences(of: "[-_]+", with: " ", options: .regularExpression)
        return s.prefix(1).uppercased() + s.dropFirst()
    }

    /// One line without Markdown's marks for bold and headings.
    static func plain(_ text: String) -> String {
        text.replacingOccurrences(of: #"\*\*|(?m)^#+\s+"#, with: "", options: .regularExpression)
            .split(whereSeparator: \.isWhitespace).joined(separator: " ")
    }

    public var runId: String {
        switch self {
        case .approvalNeeded(let a): return a.runId
        case .runFinished(let r): return r.id
        }
    }
}

/// Decides which poll results deserve a notification, never twice for the same thing during
/// one launch.
///
/// - Every waiting gate is announced once (including gates already waiting at launch: they
///   need a decision).
/// - Runs are announced when they *become* done / dead / needs-review after the first poll; the
///   first poll is only a baseline, so old finished runs don't flood the screen at launch.
public struct NotificationPlanner: Sendable {
    public private(set) var notified: Set<String> = []
    private var lastStatus: [String: String] = [:]
    private var listsAsking: Set<String> = []
    private var hasBaseline = false

    public static let announcedRunStatuses: Set<String> = ["done", "dead", "needs-review"]

    public init() {}

    public mutating func events(approvals: [Approval]?, runs: [RunSummary]?) -> [EngineEvent] {
        var out: [EngineEvent] = []
        if let approvals {
            var asking: Set<String> = []
            for a in approvals {
                // a list (one pipeline run once per row) asks once while any of its answers waits
                if let list = a.list?.id {
                    let first = asking.insert(list).inserted && !listsAsking.contains(list)
                    if !first { continue }
                }
                let e = EngineEvent.approvalNeeded(a)
                if notified.insert(e.dedupeKey).inserted { out.append(e) }
            }
            listsAsking = asking
        }
        if let runs {
            for r in runs {
                let before = lastStatus[r.id]
                lastStatus[r.id] = r.status
                if r.dedupeKey?.hasPrefix("list:") == true { continue }  // not one per row
                guard hasBaseline, before != r.status, Self.announcedRunStatuses.contains(r.status) else {
                    continue
                }
                let e = EngineEvent.runFinished(r)
                if notified.insert(e.dedupeKey).inserted { out.append(e) }
            }
            hasBaseline = true
        }
        return out
    }
}
