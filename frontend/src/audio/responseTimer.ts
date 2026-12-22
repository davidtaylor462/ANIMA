/**
 * Response time as the listener experiences it, on one clock:
 * from the last moment the microphone was loud to the first moment the reply is.
 */
export class ResponseTimer {
  private lastLoud: number | null = null
  private replyPlaying = false

  constructor(private readonly threshold = 0.01) {}

  push(tMs: number, micRms: number, remoteRms: number): number | null {
    const micLoud = micRms > this.threshold
    const remoteLoud = remoteRms > this.threshold
    const onset = remoteLoud && !this.replyPlaying
    this.replyPlaying = remoteLoud
    if (micLoud) this.lastLoud = tMs
    if (!onset || micLoud || this.lastLoud === null) return null
    const elapsed = tMs - this.lastLoud
    this.lastLoud = null
    return Math.round(elapsed)
  }
}
