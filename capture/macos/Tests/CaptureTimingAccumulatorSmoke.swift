import Foundation

@main struct CaptureTimingAccumulatorSmoke {
    static func main() {
        let timing = CaptureTimingAccumulator(source: "application_audio", domain: "coremedia_pts", timescale: 48000)
        timing.observe(timestamp: 1.0, frames: 480, sampleRate: 48000)
        timing.observe(timestamp: 1.01, frames: 480, sampleRate: 48000)
        var report = timing.report()
        precondition(report["callback_count"] as? Int == 2)
        precondition(report["frame_count"] as? Int == 960)
        precondition(report["discontinuity_count"] as? Int == 0)
        timing.observe(timestamp: 1.5, frames: 480, sampleRate: 48000)
        timing.observe(timestamp: nil, frames: 480, sampleRate: 48000)
        for i in 0..<30 {
            timing.observe(timestamp: 2.0 + Double(i), frames: 480, sampleRate: 48000)
        }
        report = timing.report()
        precondition(report["invalid_timestamp_count"] as? Int == 1)
        precondition((report["discontinuity_count"] as? Int ?? 0) > 16)
        precondition((report["events"] as? [[String: Any]])?.count == 16)
        print("PASS: CaptureTimingAccumulator progression, invalid timestamps, bounded events")
    }
}
