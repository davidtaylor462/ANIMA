/**
 * Response time as the listener experiences it, on one clock:
 * from the last moment the microphone was loud to the first moment the reply is.
 */
export class ResponseTimer {
  private lastLoud: number | null = null
  private replyPlaying = false
  private armed = false
  /** Last loud mic while awaiting: becomes the start if that reply never comes. */
  private heard: number | null = null

  constructor(private readonly threshold = 0.01) {}

  /** A reply is now awaited: what the mic hears from here on no longer moves the start. */
  arm() {
    this.disarm() // a new turn may replace one still awaited
    this.armed = true
  }

  disarm() {
    this.armed = false
    this.lastLoud = this.heard ?? this.lastLoud
    this.heard = null
  }

  push(tMs: number, micRms: number, remoteRms: number): number | null {
    const micLoud = micRms > this.threshold
    const remoteLoud = remoteRms > this.threshold
    const onset = remoteLoud && !this.replyPlaying
    this.replyPlaying = remoteLoud
    if (!this.armed) {
      if (micLoud) this.lastLoud = tMs
      return null
    }
    if (micLoud) this.heard = tMs
    if (!onset) return null
    this.heard = null
    this.armed = false
    // Talking over the reply's start: there is no honest number to report.
    if (micLoud || this.lastLoud === null) return null
    const elapsed = tMs - this.lastLoud
    this.lastLoud = null
    return Math.round(elapsed)
  }
}
