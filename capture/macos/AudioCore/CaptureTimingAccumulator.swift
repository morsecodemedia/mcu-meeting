import Foundation

/// Bounded diagnostic observations. This is not a cross-source clock mapping.
public final class CaptureTimingAccumulator {
    private let lock = NSLock()
    private let source: String
    private let domain: String
    private let timescale: Int
    private var callbacks = 0
    private var frames = 0
    private var invalid = 0
    private var discontinuities = 0
    private var events: [[String: Any]] = []
    private var first: Double?
    private var last: Double?
    private var lastFrames = 0
    private var firstHost: UInt64?
    private var lastHost: UInt64?

    public init(source: String, domain: String, timescale: Int) {
        self.source = source; self.domain = domain; self.timescale = timescale
    }

    public func observe(timestamp: Double?, frames count: Int, sampleRate: Double, hostTime: UInt64? = nil) {
        lock.lock(); defer { lock.unlock() }
        callbacks += 1
        guard count > 0, sampleRate.isFinite, sampleRate > 0 else { invalid += 1; return }
        defer { frames += count }
        if let hostTime {
            if firstHost == nil { firstHost = hostTime }
            lastHost = hostTime
        }
        guard let timestamp, timestamp.isFinite, timestamp >= 0 else { invalid += 1; return }
        if first == nil { first = timestamp }
        if let previous = last {
            let expected = previous + Double(lastFrames) / sampleRate
            let deviation = timestamp - expected
            if abs(deviation) > max(0.002, 2.0 / sampleRate) {
                discontinuities += 1
                if events.count < 16 { events.append(["callback": callbacks, "deviation_seconds": deviation]) }
            }
        }
        last = timestamp
        lastFrames = count
    }

    public func report() -> [String: Any] {
        lock.lock(); defer { lock.unlock() }
        return ["schema_version": 1, "source": source, "clock_domain": domain,
                "timescale": timescale, "callback_count": callbacks, "frame_count": frames,
                "invalid_timestamp_count": invalid, "discontinuity_count": discontinuities,
                "events": events, "first_timestamp_seconds": first as Any? ?? NSNull(),
                "last_timestamp_seconds": last as Any? ?? NSNull(),
                "first_host_ticks": firstHost as Any? ?? NSNull(),
                "last_host_ticks": lastHost as Any? ?? NSNull(),
                "timing_quality": "observed_not_aligned"]
    }

    public static func writeReport(_ report: [String: Any], to path: String) throws {
        let url = URL(fileURLWithPath: path)
        let data = try JSONSerialization.data(withJSONObject: report, options: [.sortedKeys, .prettyPrinted])
        try data.write(to: url, options: .atomic)
    }
}
